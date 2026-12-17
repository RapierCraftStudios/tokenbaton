// pcmon: a light monitor for a Windows PC (installed by pcmon.sh as the scheduled task "baton-pcmon").
// One window-less process (/target:winexe: no console, so no conhost) that never starts another process:
//   every 10 s   CPU %, RAM, GPU % and VRAM (NVML), open consoles, the 5 busiest programs, and the worst timer delay (lag)
//   as it happens  every process start, from the kernel's own process events (ETW, its own logger session): the shells in
//                WATCH with their chain of parents and command line, all others by name only
//   as it happens  SSH logins by source address (the OpenSSH/Operational log)
// Output in <dir>: log\pcmon-<day>-<hour>.jsonl (kept 48 h, 200 MB at most) and summary.json (the last hour). Every 60 s the summary
// is sent with one HTTP POST to --push (pcmon-recv.py), so nothing has to log in to the PC to read it.
// Likely secrets in command lines are masked before anything is written. C# 5: built with the compiler Windows ships.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Diagnostics.Eventing.Reader;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

static class PcMon {
  const int EVERY = 10, HOUR = 3600, KEEP_H = 48, MAX_STARTS = 20000, RECENT = 300, GROUPS = 60;
  const long MAX_LOG = 200L << 20;
  const string SESSION = "baton-pcmon";
  static readonly HashSet<string> WATCH = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
    "powershell", "pwsh", "cmd", "conhost", "openconsole", "windowsterminal", "wsl", "wslhost", "sshd", "sshd-session", "ssh", "bash" };

  static readonly HashSet<string> TOP = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "explorer", "services", "wininit", "svchost", "wslservice" };   // above these, a parent says nothing

  class Start { public long T; public string Name, Chain, Cmd; public int Pid, Par; public bool W; }
  class Login { public long T; public string User, Ip; }
  class Sample { public long T; public double Cpu; public int RamMb, Gpu, VramMb, Consoles, LagMs, Procs; public List<KeyValuePair<string, double>> Top; }
  class Proc { public string Name; public int Par; }

  static readonly object L = new object();
  static readonly LinkedList<Start> starts = new LinkedList<Start>();
  static readonly LinkedList<Login> logins = new LinkedList<Login>();
  static readonly LinkedList<Sample> samples = new LinkedList<Sample>();
  static readonly Dictionary<int, Proc> procs = new Dictionary<int, Proc>();   // pid -> name and parent (also just-ended ones)
  static readonly StringBuilder pending = new StringBuilder();                 // log lines not on disk yet
  static string dir, push, etwErr = "", sshErr = "", pushErr = "";
  static int lagMax, vramTotal, ramTotal;
  static readonly long began = Now();

  static long Now() { return (long)(DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalMilliseconds; }

  static int Main(string[] a) {
    for (int i = 0; i + 1 < a.Length; i += 2) { if (a[i] == "--dir") dir = a[i + 1]; if (a[i] == "--push") push = a[i + 1]; }
    if (dir == null) dir = AppDomain.CurrentDomain.BaseDirectory;
    bool mine; var one = new Mutex(true, @"Global\baton-pcmon", out mine); if (!mine) return 2;
    Directory.CreateDirectory(Path.Combine(dir, "log"));
    Process.GetCurrentProcess().PriorityClass = ProcessPriorityClass.BelowNormal;
    Bg(Etw, ThreadPriority.Normal); Bg(Lag, ThreadPriority.Highest); WatchSsh(); NvInit();
    Snapshot(null);
    for (int n = 1; ; n++) {
      Thread.Sleep(EVERY * 1000 - (int)(Now() % (EVERY * 1000)) + 5);
      try { Tick(); if (n % (60 / EVERY) == 0) Minute(); }
      catch (Exception e) { pushErr = "tick: " + e.Message; }
      GC.KeepAlive(one);
    }
  }

  static void Bg(ThreadStart f, ThreadPriority p) { var t = new Thread(f); t.IsBackground = true; t.Priority = p; t.Start(); }

  // ── lag: how late a 100 ms sleep wakes up, at normal priority (what a busy PC does to everyone's timers) ──
  static void Lag() {
    var w = new Stopwatch();
    while (true) { w.Restart(); Thread.Sleep(100); int late = (int)w.ElapsedMilliseconds - 116; if (late > lagMax) lagMax = late; }
  }

  // ── every 10 s ──
  static long pIdle, pTotal; static Dictionary<int, long> pCpu = new Dictionary<int, long>();
  static void Tick() {
    long idle, kern, user; GetSystemTimes(out idle, out kern, out user);
    long total = kern + user, dT = total - pTotal, dI = idle - pIdle; bool first = pTotal == 0; pTotal = total; pIdle = idle;
    var s = new Sample { T = Now(), LagMs = Interlocked.Exchange(ref lagMax, 0) };
    var use = new Dictionary<string, long>(); Snapshot(delegate(int pid, string name, long cpu) {
      s.Procs++; if (name == "conhost" || name == "OpenConsole") s.Consoles++;
      long b; if (pid != 0 && pCpu.TryGetValue(pid, out b) && cpu > b) { long u; use.TryGetValue(name, out u); use[name] = u + cpu - b; } });
    if (first || dT <= 0) return;
    s.Cpu = 100.0 * (dT - dI) / dT;
    s.Top = use.OrderByDescending(k => k.Value).Take(5).Select(k => new KeyValuePair<string, double>(k.Key, 100.0 * k.Value / dT)).ToList();
    var m = new MEMORYSTATUSEX(); m.len = 64; GlobalMemoryStatusEx(ref m);
    ramTotal = (int)(m.total >> 20); s.RamMb = (int)((m.total - m.avail) >> 20);
    NvRead(s);
    lock (L) {
      samples.AddLast(s); while (samples.First.Value.T < s.T - HOUR * 1000L) samples.RemoveFirst();
      pending.Append("{\"k\":\"s\",").Append(SampleJson(s)).Append("}\n");
    }
    Flush();
  }

  static string SampleJson(Sample s) {
    return string.Format(CultureInfo.InvariantCulture, "\"t\":{0},\"cpu\":{1:0.#},\"ram\":{2},\"gpu\":{3},\"vram\":{4},\"con\":{5},\"lag\":{6},\"n\":{7},\"top\":[{8}]",
      s.T, s.Cpu, s.RamMb, s.Gpu, s.VramMb, s.Consoles, Math.Max(0, s.LagMs), s.Procs,
      string.Join(",", s.Top.Select(k => "[" + Q(k.Key) + "," + k.Value.ToString("0.#", CultureInfo.InvariantCulture) + "]")));
  }

  // all processes in one call; pCpu is replaced by this snapshot's times
  static IntPtr snap = IntPtr.Zero; static int snapLen = 1 << 20;
  static void Snapshot(Action<int, string, long> each) {
    int need; if (snap == IntPtr.Zero) snap = Marshal.AllocHGlobal(snapLen);
    while (NtQuerySystemInformation(5, snap, snapLen, out need) != 0) {
      if (snapLen > 64 << 20) return;
      Marshal.FreeHGlobal(snap); snapLen = Math.Max(need, snapLen) + (1 << 18); snap = Marshal.AllocHGlobal(snapLen);
    }
    var now = new Dictionary<int, long>(); var live = new Dictionary<int, Proc>();
    for (IntPtr p = snap; ; ) {
      int next = Marshal.ReadInt32(p), pid = (int)Marshal.ReadInt64(p, 80), n = Marshal.ReadInt16(p, 56); IntPtr b = Marshal.ReadIntPtr(p, 64);
      string name = b == IntPtr.Zero ? "Idle" : Bare(Marshal.PtrToStringUni(b, n / 2));
      long cpu = Marshal.ReadInt64(p, 40) + Marshal.ReadInt64(p, 48);
      now[pid] = cpu; live[pid] = new Proc { Name = name, Par = (int)Marshal.ReadInt64(p, 88) };
      if (each != null) each(pid, name, cpu);
      if (next == 0) break; p = IntPtr.Add(p, next);
    }
    pCpu = now;
    lock (L) if (procs.Count > 8000 || each == null) { procs.Clear(); foreach (var k in live) procs[k.Key] = k.Value; }
  }
  static string Bare(string s) { return s.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) ? s.Substring(0, s.Length - 4) : s; }

  // ── process starts: a private system-logger ETW session with only the process events ──
  delegate void RecordCb(IntPtr rec); static RecordCb cb;   // kept alive here: native code calls it
  static IntPtr Props() {
    IntPtr p = Marshal.AllocHGlobal(1200); for (int i = 0; i < 1200; i += 4) Marshal.WriteInt32(p, i, 0);
    Marshal.WriteInt32(p, 0, 1200); Marshal.Copy(new Guid("5b1f2f0e-7d0c-4d5f-9d1a-ba70c0de7471").ToByteArray(), 0, IntPtr.Add(p, 24), 16);
    Marshal.WriteInt32(p, 40, 2); Marshal.WriteInt32(p, 44, 0x20000);        // system time; WNODE_FLAG_TRACED_GUID
    Marshal.WriteInt32(p, 48, 64); Marshal.WriteInt32(p, 52, 4); Marshal.WriteInt32(p, 56, 16);
    Marshal.WriteInt32(p, 64, 0x02000000 | 0x100); Marshal.WriteInt32(p, 68, 1); Marshal.WriteInt32(p, 72, 1);   // system logger, real time; flush 1 s; processes
    Marshal.WriteInt32(p, 116, 120); return p;
  }
  static void Etw() {
    while (true) {
      try {
        ulong h; IntPtr p = Props(); ControlTrace(0, SESSION, p, 1); p = Props();   // a session left by a killed run
        int e = StartTrace(out h, SESSION, p); if (e != 0) throw new Exception("StartTrace " + e);
        IntPtr f = Marshal.AllocHGlobal(448); for (int i = 0; i < 448; i += 4) Marshal.WriteInt32(f, i, 0);
        cb = OnRecord; Marshal.WriteIntPtr(f, 8, Marshal.StringToHGlobalUni(SESSION));
        Marshal.WriteInt32(f, 28, 0x100 | 0x10000000); Marshal.WriteIntPtr(f, 424, Marshal.GetFunctionPointerForDelegate(cb));
        ulong t = OpenTrace(f); if (t == ulong.MaxValue) throw new Exception("OpenTrace " + Marshal.GetLastWin32Error());
        etwErr = ""; e = ProcessTrace(new ulong[] { t }, 1, IntPtr.Zero, IntPtr.Zero); CloseTrace(t); etwErr = "trace ended " + e;
      } catch (Exception e) { etwErr = e.Message; }
      Thread.Sleep(30000);
    }
  }
  static readonly Guid PROC = new Guid("3d6fa8d0-fe05-11d0-9dda-00c04fd7ba7c");
  static void OnRecord(IntPtr r) {
    try {
      int op = Marshal.ReadByte(r, 45), ver = Marshal.ReadByte(r, 42); if (op != 1 && op != 3) return;   // start; already running
      var g = new byte[16]; Marshal.Copy(IntPtr.Add(r, 24), g, 0, 16); if (new Guid(g) != PROC) return;
      int len = (ushort)Marshal.ReadInt16(r, 86); var d = new byte[len]; Marshal.Copy(Marshal.ReadIntPtr(r, 96), d, 0, len);
      int pid = BitConverter.ToInt32(d, 8), par = BitConverter.ToInt32(d, 12), o = ver >= 4 ? 36 : 32;
      o = BitConverter.ToInt32(d, o) != 0 ? o + 16 + 8 + 4 * d[o + 17] : o + 4;   // the user's SID
      int z = o; while (z < len && d[z] != 0) z++; string name = Bare(Encoding.Default.GetString(d, o, z - o));
      o = z + 1; z = o; while (z + 1 < len && (d[z] != 0 || d[z + 1] != 0)) z += 2;
      string cmd = z > o ? Encoding.Unicode.GetString(d, o, z - o) : "";
      long t = (Marshal.ReadInt64(r, 16) - 116444736000000000L) / 10000;
      lock (L) {
        procs[pid] = new Proc { Name = name, Par = par }; if (op == 3) return;
        var s = new Start { T = t, Name = name, Pid = pid, Par = par, W = WATCH.Contains(name), Chain = Chain(pid) };
        s.Cmd = s.W ? Clean(cmd) : "";
        starts.AddLast(s); if (starts.Count > MAX_STARTS) starts.RemoveFirst();
        pending.Append("{\"k\":\"p\",").Append(StartJson(s)).Append("}\n");
      }
    } catch (Exception e) { etwErr = "record: " + e.Message; }
  }
  static string Chain(int pid) {   // parent < grandparent < … up to the app it came from; a run of the same name counts once
    var c = new List<string>(); Proc p; int id = pid; var seen = new HashSet<int>();
    while (seen.Count < 16 && id > 4 && seen.Add(id) && procs.TryGetValue(id, out p)) { if (id == pid || c.Count == 1 || c[c.Count - 1] != p.Name) c.Add(p.Name); if (TOP.Contains(p.Name)) break; id = p.Par; }
    return string.Join(" < ", c.Skip(1));
  }
  static string StartJson(Start s) {
    return "\"t\":" + s.T + ",\"name\":" + Q(s.Name) + ",\"pid\":" + s.Pid + ",\"ppid\":" + s.Par + ",\"chain\":" + Q(s.Chain) + (s.W ? ",\"cmd\":" + Q(s.Cmd) : "");
  }
  static readonly Regex SECRET = new Regex(@"((?:token|secret|passw(?:or)?d|pwd|api[_-]?key|auth(?:orization)?|bearer|credential|cookie)[\w-]*[""']?\s*[=:\s]\s*[""']?)(?:bearer\s+)?[^\s""'&;]+", RegexOptions.IgnoreCase | RegexOptions.Compiled);
  static readonly Regex KEYISH = new Regex(@"\b(sk|pk|rk|gh[pousr]|github_pat|xox[a-z]|AKIA|eyJ)[-_A-Za-z0-9.]{12,}|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)|[A-Za-z0-9+/=_-]{80,}", RegexOptions.Compiled);
  static string Clean(string c) {
    if (c.Length > 4000) c = c.Substring(0, 4000);
    c = KEYISH.Replace(SECRET.Replace(Regex.Replace(c, @"\s+", " "), "$1***"), "***"); return c.Length > 300 ? c.Substring(0, 300) + "…" : c;
  }

  // ── SSH logins ──
  static EventLogWatcher ssh;
  static void WatchSsh() {
    try {
      ssh = new EventLogWatcher(new EventLogQuery("OpenSSH/Operational", PathType.LogName, "*[System[EventID=4]]"));
      ssh.EventRecordWritten += delegate(object o, EventRecordWrittenEventArgs e) {
        if (e.EventRecord == null) return;
        using (e.EventRecord) {
          var m = Regex.Match(string.Join(" ", e.EventRecord.Properties.Select(p => "" + p.Value)), @"Accepted \S+ for (\S+) from (\S+)"); if (!m.Success) return;
          var g = new Login { T = Now(), User = m.Groups[1].Value, Ip = m.Groups[2].Value };
          lock (L) { logins.AddLast(g); pending.Append("{\"k\":\"ssh\",\"t\":" + g.T + ",\"user\":" + Q(g.User) + ",\"ip\":" + Q(g.Ip) + "}\n"); }
        }
      };
      ssh.Enabled = true;
    } catch (Exception e) { sshErr = e.Message; }
  }

  // ── the log, the summary, the push ──
  static void Flush() {
    string s; lock (L) { s = pending.ToString(); pending.Clear(); }
    if (s.Length > 0) File.AppendAllText(Path.Combine(dir, "log", "pcmon-" + DateTime.Now.ToString("yyyyMMdd-HH") + ".jsonl"), s);
  }
  static void Minute() {
    long now = Now(), from = now - HOUR * 1000L, size = 0;
    foreach (var f in new DirectoryInfo(Path.Combine(dir, "log")).GetFiles("pcmon-*.jsonl").OrderByDescending(x => x.Name)) {
      size += f.Length; if (f.LastWriteTimeUtc < DateTime.UtcNow.AddHours(-KEEP_H) || size > MAX_LOG) f.Delete(); }
    var b = new StringBuilder(); var me = Process.GetCurrentProcess();
    lock (L) {
      while (starts.Count > 0 && starts.First.Value.T < from) starts.RemoveFirst();
      while (logins.Count > 0 && logins.First.Value.T < from) logins.RemoveFirst();
      b.AppendFormat(CultureInfo.InvariantCulture, "{{\"v\":1,\"host\":{0},\"at\":{1},\"began\":{2},\"cores\":{3},\"ramTotal\":{4},\"vramTotal\":{5},\"self\":{{\"cpu\":{6:0.###},\"mb\":{7}}},\"errors\":{{\"etw\":{8},\"ssh\":{9},\"gpu\":{10},\"push\":{11}}}",
        Q(Environment.MachineName), now, began, Environment.ProcessorCount, ramTotal, vramTotal,
        100.0 * me.TotalProcessorTime.TotalMilliseconds / Math.Max(1, now - began) / Environment.ProcessorCount, me.WorkingSet64 >> 20, Q(etwErr), Q(sshErr), Q(nvErr), Q(pushErr));
      b.Append(",\"samples\":[").Append(string.Join(",", samples.Select(s => "{" + SampleJson(s) + "}"))).Append("]");
      b.Append(",\"minutes\":[").Append(string.Join(",", starts.GroupBy(s => s.T / 60000).OrderBy(g => g.Key).Select(g => "{\"t\":" + g.Key * 60000 + ",\"n\":{"
        + string.Join(",", g.GroupBy(s => s.Name).OrderByDescending(x => x.Count()).Take(25).Select(x => Q(x.Key) + ":" + x.Count())) + "}}"))).Append("]");
      b.Append(",\"groups\":[").Append(string.Join(",", starts.GroupBy(s => s.Name + "|" + s.Chain + "|" + Key(s.Cmd)).OrderByDescending(g => g.Count()).Take(GROUPS).Select(g => {
        var l = g.Last(); return "{\"name\":" + Q(l.Name) + ",\"chain\":" + Q(l.Chain) + ",\"cmd\":" + Q(l.Cmd) + ",\"n\":" + g.Count() + ",\"peak\":" + g.GroupBy(s => s.T / 60000).Max(x => x.Count()) + ",\"last\":" + l.T + "}"; }))).Append("]");
      b.Append(",\"recent\":[").Append(string.Join(",", starts.Where(s => s.W).Reverse().Take(RECENT).Select(s => "{" + StartJson(s) + "}"))).Append("]");
      b.Append(",\"ssh\":[").Append(string.Join(",", logins.GroupBy(x => x.T / 60000 + "|" + x.User + "|" + x.Ip).Select(g => { var l = g.First(); return "{\"t\":" + l.T / 60000 * 60000 + ",\"user\":" + Q(l.User) + ",\"ip\":" + Q(l.Ip) + ",\"n\":" + g.Count() + "}"; }))).Append("]}");
    }
    var body = new UTF8Encoding(false).GetBytes(b.ToString());
    string tmp = Path.Combine(dir, "summary.json.tmp"), dst = Path.Combine(dir, "summary.json");
    File.WriteAllBytes(tmp, body); if (File.Exists(dst)) File.Replace(tmp, dst, null); else File.Move(tmp, dst);
    if (push == null) return;
    try {
      var q = (HttpWebRequest)WebRequest.Create(push); q.Method = "POST"; q.ContentType = "application/json"; q.Timeout = 8000; q.Proxy = null; q.KeepAlive = false;
      q.ServicePoint.Expect100Continue = false; q.ContentLength = body.Length;
      using (var o = q.GetRequestStream()) o.Write(body, 0, body.Length); q.GetResponse().Close(); pushErr = "";
    } catch (Exception e) { pushErr = e.Message; }
  }
  static string Key(string c) { c = Regex.Replace(c, @"\{?[0-9a-fA-F-]{8,}\}?|\d+", "#"); return c.Length > 160 ? c.Substring(0, 160) : c; }

  static string Q(string s) {
    var b = new StringBuilder("\""); foreach (char c in s ?? "") {
      if (c == '"' || c == '\\') b.Append('\\').Append(c); else if (c < 32 || c == 0x2028 || c == 0x2029 || char.IsSurrogate(c)) b.Append("\\u").Append(((int)c).ToString("x4")); else b.Append(c); }
    return b.Append('"').ToString();
  }

  // ── GPU: NVML, in this process (nvidia-smi would be a new console process each time) ──
  static IntPtr nv = IntPtr.Zero; static string nvErr = "";
  static void NvInit() {
    try { int e = nvmlInit_v2(); if (e == 0) e = nvmlDeviceGetHandleByIndex_v2(0, out nv); if (e != 0) { nv = IntPtr.Zero; nvErr = "NVML " + e; } }
    catch (Exception e) { nvErr = e.Message; }
  }
  static void NvRead(Sample s) {
    s.Gpu = -1; s.VramMb = -1; if (nv == IntPtr.Zero) return;
    uint g, m; ulong total, free, used;
    if (nvmlDeviceGetUtilizationRates(nv, out g, out m) == 0) s.Gpu = (int)g;
    var mem = new ulong[3]; if (nvmlDeviceGetMemoryInfo(nv, mem) == 0) { total = mem[0]; free = mem[1]; used = total - free; vramTotal = (int)(total >> 20); s.VramMb = (int)(used >> 20); }
  }

  [StructLayout(LayoutKind.Sequential)] struct MEMORYSTATUSEX { public uint len, load; public ulong total, avail, tp, ap, tv, av, ae; }
  [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx(ref MEMORYSTATUSEX m);
  [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out long idle, out long kernel, out long user);
  [DllImport("ntdll.dll")] static extern int NtQuerySystemInformation(int cls, IntPtr buf, int len, out int need);
  [DllImport("advapi32.dll", EntryPoint = "StartTraceW", CharSet = CharSet.Unicode)] static extern int StartTrace(out ulong h, string name, IntPtr props);
  [DllImport("advapi32.dll", EntryPoint = "ControlTraceW", CharSet = CharSet.Unicode)] static extern int ControlTrace(ulong h, string name, IntPtr props, uint code);
  [DllImport("advapi32.dll", EntryPoint = "OpenTraceW", SetLastError = true)] static extern ulong OpenTrace(IntPtr logfile);
  [DllImport("advapi32.dll")] static extern int ProcessTrace(ulong[] h, uint n, IntPtr from, IntPtr to);
  [DllImport("advapi32.dll")] static extern int CloseTrace(ulong h);
  [DllImport(@"C:\Windows\System32\nvml.dll")] static extern int nvmlInit_v2();
  [DllImport(@"C:\Windows\System32\nvml.dll")] static extern int nvmlDeviceGetHandleByIndex_v2(uint i, out IntPtr h);
  [DllImport(@"C:\Windows\System32\nvml.dll")] static extern int nvmlDeviceGetUtilizationRates(IntPtr h, out uint gpu, out uint mem);
  [DllImport(@"C:\Windows\System32\nvml.dll")] static extern int nvmlDeviceGetMemoryInfo(IntPtr h, [Out] ulong[] mem);
}
