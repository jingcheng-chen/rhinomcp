using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Scripting;
using Microsoft.CodeAnalysis.Scripting;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;

namespace RhinoMCPPlugin.Functions;

/// <summary>
/// Globals available to C# scripts executed via ExecuteRhinoCommonCSharp
/// </summary>
public class CSharpScriptGlobals
{
    /// <summary>
    /// The active Rhino document
    /// </summary>
    public RhinoDoc doc { get; set; }

    /// <summary>
    /// StringBuilder to capture output (use output.AppendLine("..."))
    /// </summary>
    public StringBuilder output { get; set; }

    /// <summary>
    /// Optional JSON parameter object supplied by MCP feature templates.
    /// Scripts read parameters["name"] instead of receiving string-interpolated code.
    /// </summary>
    public JObject parameters { get; set; }
}

public partial class RhinoMCPFunctions
{
    private static ScriptOptions _scriptOptions;
    private static bool _scriptOptionsInitialized = false;
    private static readonly object _scriptOptionsLock = new object();

    /// <summary>
    /// Get or create cached script options for C# execution
    /// </summary>
    private static ScriptOptions GetScriptOptions()
    {
        if (_scriptOptionsInitialized)
            return _scriptOptions;

        lock (_scriptOptionsLock)
        {
            if (_scriptOptionsInitialized)
                return _scriptOptions;

            // Build script options with necessary references and imports
            _scriptOptions = ScriptOptions.Default
                // Add assembly references
                .AddReferences(
                    typeof(object).Assembly,                    // mscorlib / System.Private.CoreLib
                    typeof(System.Linq.Enumerable).Assembly,    // System.Linq
                    typeof(List<>).Assembly,                    // System.Collections.Generic
                    typeof(RhinoDoc).Assembly,                  // RhinoCommon
                    typeof(Point3d).Assembly,                   // Rhino.Geometry (same as RhinoCommon)
                    Assembly.Load("System.Runtime")             // Required for some types
                )
                // Grasshopper types by full name, e.g. Grasshopper.Instances.ActiveCanvas.
                // No Grasshopper imports: a default import could make a type name in an
                // existing script ambiguous.
                .AddReferences(GrasshopperScriptReferences())
                // Add common imports so users don't need to add using statements
                .AddImports(
                    "System",
                    "System.Collections.Generic",
                    "System.Linq",
                    "System.Text",
                    "Rhino",
                    "Rhino.Geometry",
                    "Rhino.DocObjects",
                    "Rhino.Commands"
                )
                .WithEmitDebugInformation(true)
                .WithFileEncoding(Encoding.UTF8)
                .WithFilePath("rhinomcp_script.csx");

            _scriptOptionsInitialized = true;
            return _scriptOptions;
        }
    }

    /// <summary>
    /// The Grasshopper assemblies a script may reference, or none when Grasshopper
    /// cannot be loaded: a script that only uses RhinoCommon must still run then.
    /// </summary>
    private static Assembly[] GrasshopperScriptReferences()
    {
        try
        {
            return LoadGrasshopperAssemblies();
        }
        catch (Exception e)
        {
            RhinoApp.WriteLine($"RhinoMCP: C# scripts cannot use Grasshopper types ({e.Message})");
            return Array.Empty<Assembly>();
        }
    }

    // Kept apart and not inlined so a missing Grasshopper assembly fails here,
    // inside the try above, and not while the caller is being compiled.
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static Assembly[] LoadGrasshopperAssemblies()
    {
        return new[]
        {
            typeof(Grasshopper.Instances).Assembly,             // Grasshopper
            typeof(GH_IO.Serialization.GH_Archive).Assembly     // GH_IO: .gh / .ghx files
        };
    }

    [McpCommand("execute_rhinocommon_csharp_code")]
    public JObject ExecuteRhinoCommonCSharp(JObject parameters)
    {
        var doc = RhinoDoc.ActiveDoc;
        string code = parameters["code"]?.ToString();

        if (string.IsNullOrEmpty(code))
        {
            throw new Exception("Code is required");
        }

        var output = new StringBuilder();
        bool validateOnly = OptionalBool(parameters, "validate_only", false);
        string wrappedCode = "#line 1 \"rhinomcp_script.csx\"\n" + code;

        try
        {
            if (validateOnly)
            {
                var parsed = CSharpScript.Create(wrappedCode, GetScriptOptions(), typeof(CSharpScriptGlobals));
                var diagnostics = parsed.Compile();
                var errors = diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).Select(d => d.ToString()).ToList();
                return new JObject
                {
                    ["success"] = errors.Count == 0,
                    ["valid"] = errors.Count == 0,
                    ["phase"] = "compile",
                    ["validate_only"] = true,
                    ["diagnostics"] = new JArray(errors),
                    ["message"] = errors.Count == 0 ? "Script compiled successfully; nothing was executed." : "Compilation failed."
                };
            }

            // Create the globals object that scripts can access
            var globals = new CSharpScriptGlobals
            {
                doc = doc,
                output = output,
                parameters = parameters["parameters"] as JObject ?? new JObject()
            };

            // Get cached script options
            var scriptOptions = GetScriptOptions();

            // Execute the script synchronously (we're already on the UI thread)
            var task = CSharpScript.EvaluateAsync(
                wrappedCode,
                scriptOptions,
                globals,
                typeof(CSharpScriptGlobals)
            );

            // Wait for completion
            task.Wait();

            return new JObject
            {
                ["success"] = true,
                ["output"] = output.ToString(),
                ["result"] = $"Script successfully executed!"
            };
        }
        catch (AggregateException ae)
        {
            // Unwrap aggregate exceptions to get the real error
            var innerException = ae.InnerException ?? ae;
            return BuildScriptError("runtime", innerException, output.ToString(), code);
        }
        catch (CompilationErrorException ce)
        {
            var errors = new StringBuilder();
            errors.AppendLine("Compilation failed:");
            foreach (var diagnostic in ce.Diagnostics)
            {
                errors.AppendLine($"  {diagnostic}");
            }
            var diagnosticErrors = ce.Diagnostics.Select(d => d.ToString()).ToList();
            int? firstLine = null;
            var firstError = ce.Diagnostics.FirstOrDefault();
            if (firstError != null && firstError.Location.IsInSource)
                firstLine = firstError.Location.GetLineSpan().StartLinePosition.Line + 1;
            return new JObject
            {
                ["success"] = false,
                ["phase"] = "compile",
                ["line"] = firstLine,
                ["column"] = null,
                ["code_frame"] = null,
                ["error_type"] = "CompilationErrorException",
                ["diagnostics"] = new JArray(diagnosticErrors),
                ["retryable"] = false,
                ["rollback_status"] = "not_started",
                ["output"] = output.ToString(),
                ["message"] = errors.ToString()
            };
        }
        catch (Exception e)
        {
            return BuildScriptError("runtime", e, output.ToString(), code);
        }
    }

    private static JObject BuildScriptError(string phase, Exception error, string output, string code)
    {
        int? line = ExtractScriptLine(error);
        return new JObject
        {
            ["success"] = false,
            ["phase"] = phase,
            ["line"] = line,
            ["column"] = null,
            ["code_frame"] = null,
            ["error_type"] = error.GetType().Name,
            ["error_message"] = error.Message,
            ["retryable"] = false,
            ["rollback_status"] = "manual_undo",
            ["output"] = output,
            ["message"] = $"Script {phase} error at line {(line?.ToString() ?? "unknown")}: {error.GetType().Name}: {error.Message}\nThe command is one undo step; call undo to reverse document changes if needed. File/network/process side effects are not undone."
        };
    }

    private static int? ExtractScriptLine(Exception error)
    {
        for (var e = error; e != null; e = e.InnerException)
        {
            if (string.IsNullOrEmpty(e.StackTrace)) continue;
            var match = Regex.Match(e.StackTrace, @"rhinomcp_script\.csx:line (\d+)");
            if (match.Success && int.TryParse(match.Groups[1].Value, out var line)) return line;
        }
        return null;
    }
}
