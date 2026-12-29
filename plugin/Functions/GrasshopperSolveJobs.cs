using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Grasshopper.Kernel;
using Newtonsoft.Json.Linq;
using Rhino;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private sealed class GhSolveJob
    {
        public string Id;
        public string RequestId;
        public string State = "queued";
        public DateTime StartedAtUtc = DateTime.UtcNow;
        public DateTime? FinishedAtUtc;
        public double? DurationMs;
        public int? BudgetMs;
        public bool TimedOut;
        public bool CancelRequested;
        public bool WorkerStopped;
        public bool Committed;
        public DateTime? CommittedAtUtc;
        public string Error;
        public Guid DocumentId;
        public string DocumentFingerprint;
        public JObject Summary;
    }

    private static readonly object GhSolveJobsLock = new();
    private static readonly Dictionary<string, GhSolveJob> GhSolveJobs = new();

    private static string GhDocumentFingerprint(GH_Document doc)
    {
        if (doc == null) return "";
        var parts = new List<string>();
        foreach (var o in doc.Objects.OrderBy(o => o.InstanceGuid.ToString()))
        {
            string extra = "";
            foreach (var propName in new[] { "CurrentValue", "Value", "UserText", "MultilineString" })
            {
                try
                {
                    var prop = o.GetType().GetProperty(propName);
                    if (prop != null && prop.GetIndexParameters().Length == 0)
                    {
                        var val = prop.GetValue(o);
                        if (val != null) extra += "|" + propName + "=" + val;
                    }
                }
                catch { }
            }
            if (o is IGH_Component comp)
            {
                foreach (var inp in comp.Params.Input)
                    extra += $"|in:{inp.NickName}:{inp.VolatileDataCount}:{inp.SourceCount}";
            }
            parts.Add($"{o.InstanceGuid}:{o.GetType().Name}:{o.NickName}:{o.Attributes?.Pivot.X ?? 0:0.##},{o.Attributes?.Pivot.Y ?? 0:0.##}{extra}");
        }
        return doc.DocumentID.ToString() + "|" + doc.Objects.Count + "|" + string.Join("|", parts);
    }

    private static JObject GhSolveJobToJson(GhSolveJob job)
    {
        lock (GhSolveJobsLock)
        {
            return new JObject
            {
                ["job_id"] = job.Id,
                ["request_id"] = job.RequestId,
                ["state"] = job.State,
                ["started_at"] = job.StartedAtUtc.ToString("o"),
                ["finished_at"] = job.FinishedAtUtc?.ToString("o"),
                ["elapsed_ms"] = job.DurationMs.HasValue ? (long?)job.DurationMs.Value : (long?)(DateTime.UtcNow - job.StartedAtUtc).TotalMilliseconds,
                ["budget_ms"] = job.BudgetMs,
                ["timed_out"] = job.TimedOut,
                ["cancel_requested"] = job.CancelRequested,
                ["worker_stopped"] = job.WorkerStopped,
                ["cooperative_cancel_supported"] = true,
                ["commit_supported"] = true,
                ["committed"] = job.Committed,
                ["committed_at"] = job.CommittedAtUtc?.ToString("o"),
                ["document_id"] = job.DocumentId.ToString(),
                ["error"] = job.Error,
                ["summary"] = job.Summary,
                ["poll_after_ms"] = 250,
                ["note"] = "Runs on an isolated cloned GH_Document in the background; results are a sandbox check until gh_commit_job is called. Cancellation is cooperative and cannot interrupt a single component already inside ComputeData."
            };
        }
    }

    [McpCommand("gh_solve_async")]
    public JObject GhSolveAsync(JObject parameters)
    {
        var doc = GetActiveGrasshopperDocument();
        string requestId = OptionalString(parameters, "request_id");
        lock (GhSolveJobsLock)
        {
            if (!string.IsNullOrEmpty(requestId))
            {
                var existing = GhSolveJobs.Values.FirstOrDefault(j => j.RequestId == requestId);
                if (existing != null) return GhSolveJobToJson(existing);
            }
        }

        var assessment = GhAssessSolution(new JObject());
        string risk = assessment["risk_level"]?.ToString();
        bool allowExpensive = OptionalBool(parameters, "allow_expensive", false);
        if (risk == "high" && !allowExpensive)
        {
            throw McpException.InvalidArgumentError(
                "Estimated solve risk is high; pass allow_expensive=true or simplify the graph before submitting.",
                "Call gh_set_preview_enabled(false) and gh_save_document first, or reduce Mesh Ray / component data.");
        }
        int? budgetMs = parameters["budget_ms"] != null ? parameters["budget_ms"]!.ToObject<int?>() : null;
        if (budgetMs.HasValue && budgetMs.Value <= 0)
            throw McpException.InvalidArgumentError("budget_ms must be positive.", "Pass a positive number of milliseconds, or omit budget_ms for no timeout.");

        string tempDir = Path.Combine(Path.GetTempPath(), "rhinomcp_gh_jobs");
        Directory.CreateDirectory(tempDir);
        string snapshot = Path.Combine(tempDir, Guid.NewGuid().ToString("N") + ".gh");
        var writer = new GH_DocumentIO { Document = doc };
        if (!writer.SaveQuiet(snapshot))
            throw new McpException(McpException.RhinoError, "Could not snapshot the Grasshopper document for background solve.", "Save the definition with gh_save_document and retry.");
        var reader = new GH_DocumentIO();
        if (!reader.Open(snapshot) || reader.Document == null)
            throw new McpException(McpException.RhinoError, "Could not clone the Grasshopper document for background solve.", "Retry or solve synchronously with gh_run_solution.");
        try { File.Delete(snapshot); } catch { }
        var clone = reader.Document;
        clone.PreviewMode = GH_PreviewMode.Disabled;

        var job = new GhSolveJob
        {
            Id = Guid.NewGuid().ToString("N"),
            RequestId = requestId,
            State = "running",
            DocumentId = doc.DocumentID,
            DocumentFingerprint = GhDocumentFingerprint(doc),
            BudgetMs = budgetMs
        };
        lock (GhSolveJobsLock) GhSolveJobs[job.Id] = job;
        if (budgetMs.HasValue)
        {
            int budget = budgetMs.Value;
            Task.Run(async () =>
            {
                await Task.Delay(budget);
                lock (GhSolveJobsLock)
                {
                    if (job.State == "running" || job.State == "queued" || job.State == "cancelling")
                    {
                        job.TimedOut = true;
                        job.State = "timed_out";
                    }
                }
            });
        }
        var sw = System.Diagnostics.Stopwatch.StartNew();
        Task.Run(() =>
        {
            try
            {
                lock (GhSolveJobsLock)
                {
                    if (job.CancelRequested || job.TimedOut)
                    {
                        job.State = job.TimedOut ? "timed_out" : "cancelled";
                        job.WorkerStopped = true;
                        job.FinishedAtUtc = DateTime.UtcNow;
                        return;
                    }
                }
                clone.NewSolution(true, GH_SolutionMode.CommandLine);
                sw.Stop();
                lock (GhSolveJobsLock)
                {
                    job.DurationMs = sw.Elapsed.TotalMilliseconds;
                    job.FinishedAtUtc = DateTime.UtcNow;
                    job.WorkerStopped = true;
                    if (job.BudgetMs.HasValue && sw.Elapsed.TotalMilliseconds > job.BudgetMs.Value)
                        job.TimedOut = true;
                    if (job.TimedOut)
                    {
                        job.State = "timed_out";
                        job.Summary = null;
                    }
                    else if (job.CancelRequested)
                    {
                        job.State = "cancelled";
                        job.Summary = null;
                    }
                    else
                    {
                        job.State = "succeeded";
                        job.Committed = false;
                        job.Summary = new JObject
                        {
                            ["component_count"] = clone.Objects.OfType<IGH_Component>().Count(),
                            ["object_count"] = clone.Objects.Count,
                            ["preview_mode"] = clone.PreviewMode.ToString(),
                            ["cloned"] = true,
                            ["memory_before_mb"] = Math.Round(GC.GetTotalMemory(false) / 1048576.0, 2),
                            ["memory_after_mb"] = Math.Round(GC.GetTotalMemory(false) / 1048576.0, 2)
                        };
                    }
                }
            }
            catch (Exception ex)
            {
                sw.Stop();
                lock (GhSolveJobsLock)
                {
                    job.DurationMs = sw.Elapsed.TotalMilliseconds;
                    job.FinishedAtUtc = DateTime.UtcNow;
                    job.WorkerStopped = true;
                    job.State = job.TimedOut ? "timed_out" : job.CancelRequested ? "cancelled" : "failed";
                    job.Error = ex.Message;
                }
            }
        });
        return GhSolveJobToJson(job);
    }

    [McpCommand("gh_get_solve_status", ReadOnly = true)]
    public JObject GhGetSolveStatus(JObject parameters)
    {
        string jobId = OptionalString(parameters, "job_id");
        if (string.IsNullOrWhiteSpace(jobId))
            throw McpException.InvalidArgumentError("job_id is required.", "Use the job_id returned by gh_solve_async or gh_list_jobs.");
        lock (GhSolveJobsLock)
        {
            if (!GhSolveJobs.TryGetValue(jobId, out var job))
                throw new McpException(McpException.NotFound, $"Solve job '{jobId}' not found.", "Jobs live in the current Rhino plugin session; submit a new gh_solve_async.");
            return GhSolveJobToJson(job);
        }
    }

    [McpCommand("gh_cancel_solve")]
    public JObject GhCancelSolve(JObject parameters)
    {
        string jobId = OptionalString(parameters, "job_id");
        if (string.IsNullOrWhiteSpace(jobId))
            throw McpException.InvalidArgumentError("job_id is required.", "Pass the job_id returned by gh_solve_async.");
        lock (GhSolveJobsLock)
        {
            if (!GhSolveJobs.TryGetValue(jobId, out var job))
                throw new McpException(McpException.NotFound, $"Solve job '{jobId}' not found.", "Call gh_list_jobs to inspect current jobs.");
            job.CancelRequested = true;
            if (job.State == "queued" || job.State == "running")
                job.State = "cancelling";
            return GhSolveJobToJson(job);
        }
    }

    [McpCommand("gh_commit_job")]
    public JObject GhCommitJob(JObject parameters)
    {
        string jobId = OptionalString(parameters, "job_id");
        if (string.IsNullOrWhiteSpace(jobId))
            throw McpException.InvalidArgumentError("job_id is required.", "Pass a successful job_id returned by gh_solve_async.");
        GhSolveJob job;
        lock (GhSolveJobsLock)
        {
            if (!GhSolveJobs.TryGetValue(jobId, out job))
                throw new McpException(McpException.NotFound, $"Solve job '{jobId}' not found.", "Call gh_list_jobs to inspect current jobs.");
            if (job.State != "succeeded" || job.CancelRequested || job.TimedOut)
                throw McpException.InvalidArgumentError(
                    $"Job '{jobId}' cannot be committed (state={job.State}, timed_out={job.TimedOut}, cancel_requested={job.CancelRequested}).",
                    "Only a completed, non-cancelled, non-timed-out job can be committed; run gh_solve_async again.");
            if (job.Committed)
                return GhSolveJobToJson(job);
        }
        var doc = GetActiveGrasshopperDocument();
        if (doc.DocumentID != job.DocumentId || GhDocumentFingerprint(doc) != job.DocumentFingerprint)
            throw McpException.InvalidArgumentError(
                "Job cannot be committed: the active Grasshopper document changed since submission.",
                "Submit a new gh_solve_async for the current definition; stale sandbox results are never applied.");
        RunGrasshopperSolution(doc, true);
        lock (GhSolveJobsLock)
        {
            job.Committed = true;
            job.CommittedAtUtc = DateTime.UtcNow;
            return GhSolveJobToJson(job);
        }
    }

    [McpCommand("gh_list_jobs", ReadOnly = true)]
    public JObject GhListJobs(JObject parameters)
    {
        lock (GhSolveJobsLock)
        {
            return new JObject
            {
                ["job_count"] = GhSolveJobs.Count,
                ["jobs"] = new JArray(GhSolveJobs.Values.OrderByDescending(j => j.StartedAtUtc).Select(GhSolveJobToJson))
            };
        }
    }
}
