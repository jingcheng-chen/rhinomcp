using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using Newtonsoft.Json.Linq;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>
    /// Optionally writes a captured image to the Rhino host and updates the response
    /// with saved_path/file_size_bytes/overwritten/image_sha256 metadata. The write is
    /// atomic (staging file then read-back then move) and never touches the document.
    /// </summary>
    private static void FinalizeCaptureImage(JObject parameters, JObject result, string base64Data, string mimeType)
    {
        bool returnImage = OptionalBool(parameters, "return_image", true);
        string savePath = OptionalString(parameters, "save_to_path");
        result["return_image"] = returnImage;

        if (!string.IsNullOrWhiteSpace(savePath))
        {
            bool overwrite = OptionalBool(parameters, "overwrite", false);
            string trimmed = savePath.Trim();
            if (trimmed.StartsWith("~", StringComparison.Ordinal))
            {
                throw McpException.InvalidArgumentError(
                    "save_to_path must be an absolute path on the Rhino host (a leading ~ is not expanded).",
                    "Pass a full path such as C:\\temp\\capture.png or /tmp/capture.png.");
            }
            string fullPath;
            try
            {
                fullPath = Path.GetFullPath(trimmed);
            }
            catch (Exception ex)
            {
                throw McpException.InvalidArgumentError(
                    $"Invalid save_to_path '{savePath}': {ex.Message}",
                    "Pass a valid absolute file path on the Rhino host.");
            }
            if (!Path.IsPathRooted(trimmed))
            {
                throw McpException.InvalidArgumentError(
                    $"save_to_path must be absolute; got '{savePath}'.",
                    "Pass a full path including drive/root, for example C:\\temp\\capture.png.");
            }
            string dir = Path.GetDirectoryName(fullPath);
            if (string.IsNullOrEmpty(dir) || !Directory.Exists(dir))
            {
                throw McpException.InvalidArgumentError(
                    $"The directory for save_to_path does not exist: '{dir}'.",
                    "Create the target directory first or choose an existing directory.");
            }
            string ext = Path.GetExtension(fullPath).ToLowerInvariant();
            bool isJpeg = mimeType.IndexOf("jpeg", StringComparison.OrdinalIgnoreCase) >= 0;
            bool validExt = isJpeg ? (ext == ".jpg" || ext == ".jpeg") : ext == ".png";
            if (!validExt)
            {
                throw McpException.InvalidArgumentError(
                    $"save_to_path extension '{ext}' does not match image format '{mimeType}'.",
                    isJpeg ? "Use a .jpg or .jpeg extension for format='jpeg'." : "Use a .png extension for format='png'.");
            }
            bool existed = File.Exists(fullPath);
            if (existed && !overwrite)
            {
                throw McpException.InvalidArgumentError(
                    $"File already exists: '{fullPath}'.",
                    "Pass overwrite=true or choose a new save_to_path.");
            }

            byte[] bytes = Convert.FromBase64String(base64Data);
            string staging = Path.Combine(dir, "." + Path.GetFileNameWithoutExtension(fullPath) + "." + Guid.NewGuid().ToString("N") + ".staging" + ext);
            bool cleaned = false;
            try
            {
                File.WriteAllBytes(staging, bytes);
                byte[] readBack = File.ReadAllBytes(staging);
                if (readBack.Length != bytes.Length || !readBack.SequenceEqual(bytes))
                {
                    throw new IOException("image staging read-back verification failed");
                }
                File.Move(staging, fullPath, overwrite);
                cleaned = true;
                using var sha = SHA256.Create();
                string hash = string.Concat(sha.ComputeHash(bytes).Select(b => b.ToString("x2")));
                result["saved"] = true;
                result["saved_path"] = fullPath;
                result["overwritten"] = existed;
                result["file_size_bytes"] = bytes.LongLength;
                result["image_sha256"] = hash;
                result["staging_cleaned"] = true;
            }
            catch (McpException)
            {
                throw;
            }
            catch (Exception ex)
            {
                throw new McpException(McpException.RhinoError,
                    $"Could not write image to '{fullPath}': {ex.Message}",
                    "Close any program holding the file, check permissions, or choose another save_to_path.");
            }
            finally
            {
                if (!cleaned && File.Exists(staging))
                {
                    try { File.Delete(staging); } catch { /* best effort */ }
                }
            }
        }
        else
        {
            result["saved"] = false;
        }

        if (!returnImage)
        {
            result.Remove("image_data");
        }
    }
}
