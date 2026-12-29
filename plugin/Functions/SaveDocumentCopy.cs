using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.FileIO;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>How many invalid object ids save_document_copy lists.</summary>
    public const int SaveCopyInvalidIdCap = 50;

    // Write a .3dm copy of the active document to a path on this machine, and
    // publish it only after the written archive reads back. ReadOnly: the
    // document, its path, name, modified flag and selection stay as they are,
    // so no undo record is opened. The file is staged beside the destination
    // and moved into place last, so a failed write or read-back leaves an
    // existing destination intact.
    [McpCommand("save_document_copy", ReadOnly = true)]
    public JObject SaveDocumentCopy(JObject parameters)
    {
        string destination = ResolveSaveDestination(parameters, "save_document_copy", ".3dm", "Rhino's native format");
        bool overwrite = IsGiven(parameters, "overwrite") && castToBool(parameters["overwrite"]);

        if (File.Exists(destination) && !overwrite)
            throw SaveCopyDestinationExists(destination);

        var doc = RhinoDoc.ActiveDoc ?? throw new McpException(
            McpException.RhinoError, "No active document to save", "Open or create a document in Rhino, then retry.");

        string staging = StagingPath(destination);
        try
        {
            WriteSaveCopyStaging(doc, staging, destination);
            ReadSaveCopyArchive(staging, destination, out JObject archive, out JObject validity);
            bool overwritten = PublishStagedFile(staging, destination, overwrite);

            return new JObject
            {
                ["path"] = destination,
                ["overwritten"] = overwritten,
                ["file_size_bytes"] = new FileInfo(destination).Length,
                ["archive"] = archive,
                ["geometry_validity"] = validity,
            };
        }
        finally
        {
            DeleteStagedFile(staging);
        }
    }

    private static string StagingPath(string destination) => Path.Combine(
        Path.GetDirectoryName(destination),
        $"{Path.GetFileNameWithoutExtension(destination)}.{Guid.NewGuid().ToString("N").Substring(0, 8)}.staging{Path.GetExtension(destination)}");

    // Moves a verified file into place and says whether it replaced one.
    private static bool PublishStagedFile(string staging, string destination, bool overwrite)
    {
        bool overwritten = File.Exists(destination);
        try
        {
            // With overwrite false this refuses a file that appeared since the first check.
            File.Move(staging, destination, overwrite);
            return overwritten;
        }
        catch (IOException) when (!overwrite && File.Exists(destination))
        {
            throw SaveCopyDestinationExists(destination);
        }
        catch (Exception e) when (e is UnauthorizedAccessException || e is IOException)
        {
            throw new McpException(
                McpException.RhinoError,
                $"Could not write '{destination}' on the Rhino host: {e.Message}",
                overwrite
                    ? "Close the file in any program that has it open and check its permissions, or choose another path."
                    : "Check the folder's permissions on the Rhino host, or choose another path.");
        }
    }

    // Does nothing after PublishStagedFile moved the file.
    private static void DeleteStagedFile(string staging)
    {
        try
        {
            if (File.Exists(staging)) File.Delete(staging);
        }
        catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
        {
            RhinoApp.WriteLine($"Could not remove the staging file {staging}: {e.Message}");
        }
    }

    // The absolute destination of a command that saves a file, or the refusal
    // that says what to pass instead.
    private static string ResolveSaveDestination(JObject parameters, string command, string extension, string format)
    {
        string path = parameters["path"]?.Type == JTokenType.String ? parameters["path"].ToString() : null;
        if (string.IsNullOrWhiteSpace(path))
            throw new McpException(
                McpException.InvalidArgument,
                $"{command} needs a path",
                $"Pass path as an absolute {extension} path on the Rhino host, for example /Users/name/Models/part{extension}.");

        if (path.StartsWith("~", StringComparison.Ordinal))
            throw new McpException(
                McpException.InvalidArgument,
                $"Path '{path}' starts with ~, which is not expanded on the Rhino host",
                $"Pass the full absolute path, for example /Users/name/Models/part{extension}.");

        if (!Path.IsPathFullyQualified(path))
            throw new McpException(
                McpException.InvalidArgument,
                $"Path '{path}' is not an absolute path on the Rhino host",
                $"Pass an absolute path such as /Users/name/Models/part{extension} or C:\\Models\\part{extension}.");

        if (!string.Equals(Path.GetExtension(path), extension, StringComparison.OrdinalIgnoreCase))
            throw new McpException(
                McpException.InvalidArgument,
                $"Path '{path}' does not end in {extension}",
                $"Pass a path that ends in {extension}; this command writes {format} only.");

        string destination;
        try
        {
            destination = Path.GetFullPath(path);
        }
        catch (Exception e) when (e is ArgumentException || e is NotSupportedException || e is PathTooLongException)
        {
            throw new McpException(
                McpException.InvalidArgument,
                $"Path '{path}' is not a usable path on the Rhino host: {e.Message}",
                $"Pass an absolute {extension} path without invalid characters.");
        }

        string directory = Path.GetDirectoryName(destination);
        if (string.IsNullOrEmpty(directory) || !Directory.Exists(directory))
            throw new McpException(
                McpException.NotFound,
                $"Folder '{directory}' does not exist on the Rhino host",
                "Pass a path inside an existing folder on the machine Rhino runs on; this command does not create folders.");

        if (Directory.Exists(destination))
            throw new McpException(
                McpException.InvalidArgument,
                $"Path '{destination}' is a folder on the Rhino host, not a file",
                $"Pass a file path that ends in {extension}.");

        return destination;
    }

    private static McpException SaveCopyDestinationExists(string destination) => new McpException(
        McpException.InvalidArgument,
        $"File '{destination}' already exists on the Rhino host; it was left unchanged",
        "Pass overwrite=true to replace it, or choose another path.");

    private static void WriteSaveCopyStaging(RhinoDoc doc, string staging, string destination)
    {
        var options = new FileWriteOptions
        {
            SuppressDialogBoxes = true,
            SuppressAllInput = true,
            WriteSelectedObjectsOnly = false,
            UpdateDocumentPath = false,
        };

        bool written;
        try
        {
            written = doc.Write3dmFile(staging, options);
        }
        catch (Exception e) when (e is not McpException)
        {
            throw SaveCopyWriteFailed(destination, e.Message);
        }
        if (!written || !File.Exists(staging))
            throw SaveCopyWriteFailed(destination, "Rhino reported that the file was not written");
    }

    private static McpException SaveCopyWriteFailed(string destination, string reason) => new McpException(
        McpException.RhinoError,
        $"Rhino could not write a copy next to '{destination}' on the Rhino host: {reason}",
        "Check that the folder is writable and has free space on the machine Rhino runs on, or choose another folder.");

    // Reads the written archive without opening it as a document. Instance
    // definition geometry is skipped so the count matches the document's
    // objects. Hidden objects are in the archive and are counted, so the count
    // can exceed get_context's, which lists visible and locked objects only.
    private void ReadSaveCopyArchive(string staging, string destination, out JObject archive, out JObject validity)
    {
        File3dm file;
        try
        {
            file = File3dm.Read(staging);
        }
        catch (Exception e) when (e is not McpException)
        {
            throw SaveCopyReadBackFailed(destination, e.Message);
        }
        if (file == null)
            throw SaveCopyReadBackFailed(destination, "the written file is not a readable .3dm archive");

        using (file)
        {
            var typeCounts = new Dictionary<string, int>();
            var invalidIds = new JArray();
            int objectCount = 0, invalidCount = 0;

            foreach (File3dmObject obj in file.Objects)
            {
                if (obj.Attributes?.Mode == ObjectMode.InstanceDefinitionObject) continue;

                objectCount++;
                var geometry = obj.Geometry;
                string type = geometry == null ? "UNKNOWN" : GetNormalizedType(geometry);
                typeCounts[type] = typeCounts.TryGetValue(type, out int n) ? n + 1 : 1;

                if (geometry == null || !geometry.IsValid)
                {
                    invalidCount++;
                    if (invalidIds.Count < SaveCopyInvalidIdCap) invalidIds.Add(obj.Id.ToString());
                }
            }

            var countsByType = new JObject();
            foreach (var pair in typeCounts.OrderByDescending(p => p.Value).ThenBy(p => p.Key, StringComparer.Ordinal))
                countsByType[pair.Key] = pair.Value;

            int archiveVersion = file.ArchiveVersion;
            archive = new JObject
            {
                ["units"] = file.Settings.ModelUnitSystem.ToString(),
                // 80 for Rhino 8; before Rhino 5 (50) the number is the version itself.
                ["file_version"] = archiveVersion >= 50 ? archiveVersion / 10 : archiveVersion,
                ["object_count"] = objectCount,
                ["counts_by_type"] = countsByType,
            };
            validity = new JObject
            {
                ["valid_count"] = objectCount - invalidCount,
                ["invalid_count"] = invalidCount,
                ["invalid_object_ids"] = invalidIds,
                ["invalid_ids_truncated"] = invalidCount > invalidIds.Count,
            };
        }
    }

    private static McpException SaveCopyReadBackFailed(string destination, string reason) => new McpException(
        McpException.RhinoError,
        $"The copy written for '{destination}' on the Rhino host could not be read back: {reason}. Nothing was published and any existing file was left unchanged",
        "Retry once; if it fails again, save to another folder on the Rhino host and check its free space.");
}
