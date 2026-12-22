// an.exe <etl> <symbol path> <pid> <out dir>: the UI thread of one process: what it runs, when it stops pumping, who it waits for
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Text;
using Microsoft.Diagnostics.Symbols; using Microsoft.Diagnostics.Tracing; using Microsoft.Diagnostics.Tracing.Etlx; using Microsoft.Diagnostics.Tracing.Parsers.Kernel;
class P { static void Main(string[] a) {
  string etl = a[0], sym = a[1]; int pid = int.Parse(a[2]); string outd = a[3]; Directory.CreateDirectory(outd);
  var etlx = Path.ChangeExtension(etl, ".etlx");
  if (!File.Exists(etlx)) TraceLog.CreateFromEventTraceLogFile(etl, etlx, new TraceLogOptions { ContinueOnError = true, MaxEventCount = 200000000 });
  var log = new TraceLog(etlx); var proc = log.Processes.Where(p => p.ProcessID == pid).OrderByDescending(p => p.CPUMSec).First();
  var w = new StreamWriter(Path.Combine(outd, "report.txt")); void L(string s) { w.WriteLine(s); Console.WriteLine(s); }
  L($"trace {log.SessionStartTime:s} {log.SessionDuration.TotalSeconds:n1} s, lost {log.EventsLost}, process {proc.Name} {pid} cpu {proc.CPUMSec:n0} ms");
  L("providers: " + string.Join("; ", log.Stats.GroupBy(c => c.ProviderName).Select(g => g.Key + "=" + g.Sum(c => c.Count)).Take(40)));
  L("top processes by cpu: " + string.Join(", ", log.Processes.OrderByDescending(p => p.CPUMSec).Take(14).Select(p => $"{p.Name}:{p.ProcessID}={p.CPUMSec:n0}")));
  foreach (var t in proc.Threads.OrderByDescending(t => t.CPUMSec).Take(12)) L($"  thread {t.ThreadID} cpu {t.CPUMSec:n0} ms start {t.StartTimeRelativeMSec:n0} {t.ThreadInfo}");
  var ui = proc.Threads.OrderByDescending(t => t.CPUMSec).First(); ui = proc.Threads.Where(t => (t.ThreadInfo ?? "").Contains("CrBrowserMain")).OrderByDescending(t => t.CPUMSec).FirstOrDefault() ?? ui; int tid = a.Length > 4 && int.TryParse(a[4], out var tt) ? tt : ui.ThreadID; L("ui thread = " + tid);
  using var sr = new SymbolReader(TextWriter.Null, sym) { SecurityCheck = p => true };
  foreach (var m in proc.LoadedModules) { var n = m.Name.ToLowerInvariant(); if (n == "baton" || n == "ntdll" || n.StartsWith("uiautomation") || n == "win32u" || n == "user32" || n == "oleacc" || n == "combase" || n == "rpcrt4" || n == "kernelbase" || n == "ntoskrnl")
      try { log.CodeAddresses.LookupSymbolsForModule(sr, m.ModuleFile); } catch (Exception e) { L("sym " + n + ": " + e.Message); } }
  string F(TraceCodeAddress c) => c.FullMethodName is { Length: > 0 } f ? f : (c.ModuleName + "!?");
  // samples
  var incl = new Dictionary<string, int>(); var self = new Dictionary<string, int>(); var tl = new SortedDictionary<int, int>(); int ns = 0;
  var folded = new Dictionary<string, int>(); var samples = new List<(double t, string[] st)>();
  var sw = new List<(double on, double off, string wait)>(); double on = -1;
  var waits = new List<(double s, double d, string k)>(); double offT = -1; var focus = new List<string>(); var w32 = new Dictionary<string,int>();
  L("all baton processes: " + string.Join(", ", log.Processes.Where(p => p.Name == "baton").Select(p => $"{p.ProcessID}={p.CPUMSec:n0}ms [{(p.CommandLine ?? "").Split("--type=").Last().Split(' ')[0]}]")));
  var ready = new Dictionary<string, int>(); var ui32 = new List<string>();
  foreach (var e in log.Events) {
    if (e.ProviderName.Contains("Win32k")) { w32[e.EventName] = w32.GetValueOrDefault(e.EventName) + 1; if (e.EventName.Contains("Focus") || e.EventName.Contains("Delay") || e.EventName.Contains("Hung") || e.EventName.Contains("Unresp")) focus.Add($"{e.TimeStampRelativeMSec:n0} {e.EventName} " + string.Join(" ", e.PayloadNames.Select(n => { try { return n + "=" + e.PayloadStringByName(n); } catch { return n; } }))); }
    if (e is SampledProfileTraceData sp && sp.ThreadID == tid && sp.ProcessID == pid) { var l = new List<string>(); for (var c = e.CallStack(); c != null; c = c.Caller) l.Add(F(c.CodeAddress)); if (l.Count == 0) continue;
      ns++; var arr = l.ToArray(); samples.Add((e.TimeStampRelativeMSec, arr)); self[l[0]] = self.GetValueOrDefault(l[0]) + 1; foreach (var f in l.Distinct()) incl[f] = incl.GetValueOrDefault(f) + 1;
      l.Reverse(); var k = string.Join(";", l); folded[k] = folded.GetValueOrDefault(k) + 1; }
    else if (e is CSwitchTraceData cs) { if (cs.NewThreadID == tid) { on = e.TimeStampRelativeMSec; if (offT >= 0 && on - offT > 200) { var l = new List<string>(); for (var c = e.CallStack(); c != null && l.Count < 60; c = c.Caller) l.Add(F(c.CodeAddress)); waits.Add((offT, on - offT, string.Join(" < ", l.Where(f => !f.Contains("!?")).Take(14)))); } }
      if (cs.OldThreadID == tid) offT = e.TimeStampRelativeMSec; if (cs.OldThreadID == tid && on >= 0) { sw.Add((on, e.TimeStampRelativeMSec, cs.OldThreadWaitReason.ToString())); on = -1; } }
    else if (e.ProviderName.Contains("Win32k") && e.ProcessID == pid && ui32.Count < 400 && (e.EventName.Contains("Delay") || e.EventName.Contains("Hung") || e.EventName.Contains("Responsive"))) ui32.Add($"{e.TimeStampRelativeMSec:n0} {e.EventName} {e.ToString().Replace("\n", " ")}".Substring(0, Math.Min(400, e.ToString().Length)));
  }
  L($"ui samples {ns}");
  L("-- win32k events: " + string.Join("; ", w32.OrderByDescending(k => k.Value).Take(40).Select(k => k.Key + "=" + k.Value)));
  L("-- focus"); foreach (var f in focus.Take(60)) L("  " + f);
  L($"-- waits > 200 ms: {waits.Count}; not in the message pump: {waits.Count(x => !x.k.Contains("MessagePumpForUI::WaitForWork"))}");
  foreach (var g in waits.GroupBy(x => x.k).OrderByDescending(g => g.Sum(x => x.d)).Take(15)) L($"  n={g.Count()} total {g.Sum(x => x.d):n0} ms longest {g.Max(x => x.d):n0} ms: {g.Key}");
  L("-- ui delay events"); foreach (var s in ui32.Take(60)) L("  " + s);
  // stretches: merge on-CPU periods separated by < 5 ms; anything over 200 ms is a block
  var bl = new List<(double s, double e)>(); foreach (var (o, f, _) in sw) if (bl.Count > 0 && o - bl[^1].e < 5) bl[^1] = (bl[^1].s, f); else bl.Add((o, f));
  L($"-- on-cpu stretches > 200 ms: {bl.Count(b => b.e - b.s > 200)}, total {bl.Where(b => b.e - b.s > 200).Sum(b => b.e - b.s):n0} ms");
  foreach (var b in bl.Where(b => b.e - b.s > 200)) { var ss = samples.Where(x => x.t >= b.s && x.t <= b.e).ToList();
    var top = ss.SelectMany(x => x.st.Distinct()).Where(f => f.Contains("AX") || f.Contains("Accessib") || f.Contains("uia", StringComparison.OrdinalIgnoreCase) || f.Contains("v8::") || f.Contains("Storage") || f.Contains("Broadcast") || f.Contains("electron::")).GroupBy(f => f).OrderByDescending(g => g.Count()).Take(6).Select(g => $"{g.Key} {100.0 * g.Count() / Math.Max(1, ss.Count):n0}%");
    L($"  {b.s,9:n0} ms  +{b.e - b.s,7:n0} ms  {ss.Count} samples  " + string.Join(" | ", top)); }
  L("-- top inclusive"); foreach (var k in incl.OrderByDescending(k => k.Value).Take(110)) L($"  {100.0 * k.Value / ns,5:n1}%  {k.Key}");
  L("-- top self"); foreach (var k in self.OrderByDescending(k => k.Value).Take(40)) L($"  {100.0 * k.Value / ns,5:n1}%  {k.Key}");
  File.WriteAllLines(Path.Combine(outd, "folded.txt"), folded.OrderByDescending(k => k.Value).Select(k => k.Key + " " + k.Value));
  File.WriteAllLines(Path.Combine(outd, "cswitch.csv"), sw.Select(x => $"{x.on:f2},{x.off:f2},{x.wait}"));
  w.Close(); } }
