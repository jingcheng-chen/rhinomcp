using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;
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
}

public partial class RhinoMCPFunctions
{
    private static ScriptOptions _scriptOptions;
    private static bool _scriptOptionsInitialized = false;
    // Names the script in compiler messages and in the stack frames that
    // ScriptErrorPosition reads.
    private const string ScriptFileName = "rhinomcp_script.csx";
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
                // Line numbers in the stack frames of a script that throws.
                .WithEmitDebugInformation(true)
                .WithFileEncoding(Encoding.UTF8)
                .WithFilePath(ScriptFileName);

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

    /// <summary>
    /// Compile and run a C# script. validate_only stops after compiling.
    /// rollback_on_error takes the document changes of a script that throws back
    /// out; when that cannot be promised, the script is refused before it runs.
    /// </summary>
    [McpCommand("execute_rhinocommon_csharp_code", SupportsValidateOnly = true)]
    public JObject ExecuteRhinoCommonCSharp(JObject parameters)
    {
        var doc = RhinoDoc.ActiveDoc;
        string code = parameters["code"]?.ToString();

        if (string.IsNullOrEmpty(code))
        {
            throw new Exception("Code is required");
        }

        var script = CSharpScript.Create(code, GetScriptOptions(), typeof(CSharpScriptGlobals));
        if (OptionalBool(parameters, "validate_only", false))
        {
            var problems = script.Compile();
            return problems.Any(d => d.Severity == DiagnosticSeverity.Error)
                ? CompileErrorResult(problems)
                : new JObject
                {
                    ["success"] = true,
                    ["output"] = "",
                    ["result"] = "The script compiles. Nothing was run."
                };
        }

        bool rollbackOnError = OptionalBool(parameters, "rollback_on_error", false);
        if (rollbackOnError) RequireOwnUndoRecord(doc);

        var output = new StringBuilder();
        try
        {
            // Run synchronously: we're already on the UI thread.
            script.RunAsync(new CSharpScriptGlobals { doc = doc, output = output }).Wait();
            return new JObject
            {
                ["success"] = true,
                ["output"] = output.ToString(),
                ["result"] = $"Script successfully executed!"
            };
        }
        catch (CompilationErrorException ce)
        {
            return CompileErrorResult(ce.Diagnostics);
        }
        catch (Exception e)
        {
            // Wait() wraps what the script threw in an AggregateException.
            var error = (e as AggregateException)?.InnerException ?? e;
            bool? rolledBack = rollbackOnError ? RollBackCurrentCommand(doc) : (bool?)null;
            return RuntimeErrorResult(error, output.ToString(), rolledBack);
        }
    }

    private static JObject CompileErrorResult(IEnumerable<Diagnostic> diagnostics)
    {
        var errors = diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).ToList();
        var message = new StringBuilder();
        message.AppendLine("Compilation failed, so nothing was run:");
        foreach (var error in errors)
        {
            message.AppendLine($"  {error}");
        }

        var position = errors.FirstOrDefault(e => e.Location.IsInSource)?.Location.GetLineSpan().StartLinePosition;
        return new JObject
        {
            ["success"] = false,
            ["phase"] = "compile",
            ["line"] = position?.Line + 1,
            ["column"] = position?.Character + 1,
            ["output"] = "",
            ["message"] = message.ToString()
        };
    }

    private static JObject RuntimeErrorResult(Exception error, string output, bool? rolledBack)
    {
        var (line, column) = ScriptErrorPosition(error);
        var message = new StringBuilder();
        message.Append("Script failed");
        if (line != null) message.Append($" at line {line}");
        message.AppendLine($": {error.GetType().Name}: {error.Message}");
        for (var cause = error.InnerException; cause != null; cause = cause.InnerException)
        {
            message.AppendLine($"Caused by {cause.GetType().Name}: {cause.Message}");
        }
        message.Append(rolledBack switch
        {
            true => "Its document changes were rolled back.",
            false => "Its document changes could not be rolled back; the script ended its own undo step or closed the document.",
            null => "Anything it changed before that is still in the document."
        });

        var result = new JObject
        {
            ["success"] = false,
            ["phase"] = "runtime",
            ["line"] = line,
            ["column"] = column,
            ["error_type"] = error.GetType().Name,
            ["output"] = output,
            ["message"] = message.ToString()
        };
        if (rolledBack != null) result["rolled_back"] = rolledBack;
        return result;
    }

    /// <summary>
    /// Where in the script the error was thrown: the innermost frame that is
    /// script code, so a failing RhinoCommon call points at the line calling it.
    /// </summary>
    private static (int? Line, int? Column) ScriptErrorPosition(Exception error)
    {
        for (var e = error; e != null; e = e.InnerException)
        {
            foreach (var frame in new StackTrace(e, true).GetFrames())
            {
                if (frame.GetFileName()?.EndsWith(ScriptFileName, StringComparison.Ordinal) == true
                    && frame.GetFileLineNumber() > 0)
                    return (frame.GetFileLineNumber(), frame.GetFileColumnNumber());
            }
        }
        return (null, null);
    }
}
