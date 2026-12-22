// uia.exe <seconds> <mode> <log>: beside a running baton test window on the same desktop.
//   mode "probe": only asks each of its windows "are you there" (SendMessageTimeout WM_NULL, 3 s) every 100 ms, as Windows does
//   mode "va":    the same, and also what Voice Access was seen doing on the owner's PC (trace of 2026-12-22 13:39): reads the
//                 window once, which turns the accessibility tree on, then stays attached (window-event hooks), reading again every 15 s
//   mode "scan":  harsher: hooks, and listens for structure, name, position and text changes and focus over the whole window and
//                 re-reads every control it could name (name, rectangle, type), 700 ms after the last time
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Linq; using System.Runtime.InteropServices; using System.Text; using System.Threading; using System.Windows.Automation;
static class U {
  delegate bool EP(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(EP e, IntPtr p);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SendMessageTimeout(IntPtr h, uint m, IntPtr w, IntPtr l, uint f, uint t, out IntPtr r);
  static List<IntPtr> Wins(string proc) { var pids = new HashSet<uint>(Process.GetProcessesByName(proc).Where(p => p.SessionId == Process.GetCurrentProcess().SessionId).Select(p => (uint)p.Id)); var o = new List<IntPtr>();
    EnumWindows((h, p) => { uint pid; GetWindowThreadProcessId(h, out pid); var c = new StringBuilder(64); GetClassName(h, c, 64); if (pids.Contains(pid) && c.ToString() == "Chrome_WidgetWin_1") o.Add(h); return true; }, IntPtr.Zero); return o; }
  static void Dump(string proc, TextWriter L) { EnumWindows((h, p) => { uint pid; GetWindowThreadProcessId(h, out pid); var c = new StringBuilder(64); GetClassName(h, c, 64); string n = "?"; try { n = Process.GetProcessById((int)pid).ProcessName; } catch { } L.WriteLine("  {0} {1} {2} visible={3}", n, pid, c, IsWindowVisible(h)); return true; }, IntPtr.Zero); }
  delegate void WEP(IntPtr h, uint ev, IntPtr w, int o, int c, uint t, uint ms);
  [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint a, uint b, IntPtr m, WEP f, uint pid, uint tid, uint fl);
  [StructLayout(LayoutKind.Sequential)] struct MSG { public IntPtr h; public uint m; public IntPtr w, l; public uint t; public int x, y; }
  [DllImport("user32.dll")] static extern int GetMessage(out MSG m, IntPtr h, uint a, uint b);
  [DllImport("user32.dll")] static extern IntPtr DispatchMessage(ref MSG m);
  static long winev; static WEP hook = (h, ev, w, o, c, t, ms) => { winev++; };
  static void Hooks() { var th = new Thread(() => { SetWinEventHook(1, 0x7fffffff, IntPtr.Zero, hook, 0, 0, 0); MSG m; while (GetMessage(out m, IntPtr.Zero, 0, 0) > 0) DispatchMessage(ref m); }); th.IsBackground = true; th.Start(); }
  static volatile bool changed = true; static int events;
  static void Main(string[] a) {
    int secs = int.Parse(a[0]); bool va = a[1] != "probe"; int every = a[1] == "scan" ? 700 : 15000; string proc = a.Length > 3 ? a[3] : "batontest"; var L = TextWriter.Synchronized(new StreamWriter(a[2]) { AutoFlush = true });
    var ws = Wins(proc); L.WriteLine("windows " + ws.Count); if (ws.Count == 0) { Dump(proc, L); return; } var end = DateTime.UtcNow.AddSeconds(secs);
    var gaps = new List<double>(); int probes = 0, un = 0;
    var pt = new Thread(() => { while (DateTime.UtcNow < end) { foreach (var h in ws) { var s = Stopwatch.StartNew(); IntPtr r; var ok = SendMessageTimeout(h, 0, IntPtr.Zero, IntPtr.Zero, 0, 3000, out r); var ms = s.Elapsed.TotalMilliseconds; probes++; if (ok == IntPtr.Zero) un++; if (ms > 200) { lock (gaps) gaps.Add(ms); L.WriteLine("stall {0:HH:mm:ss.f} {1:n0} ms{2}", DateTime.Now, ms, ok == IntPtr.Zero ? " UNANSWERED" : ""); } } Thread.Sleep(100); } }); pt.Start();
    int scans = 0; double scanMs = 0, scanMax = 0; int found = 0;
    if (va) { Hooks(); try {
      var roots = ws.Select(h => AutomationElement.FromHandle(h)).ToList();
      foreach (var r in roots) Automation.AddStructureChangedEventHandler(r, TreeScope.Subtree, (o, e) => { events++; changed = true; });
      foreach (var r in roots) { Automation.AddAutomationPropertyChangedEventHandler(r, TreeScope.Subtree, (o, e) => { Interlocked.Increment(ref events); changed = true; }, AutomationElement.NameProperty, AutomationElement.BoundingRectangleProperty, AutomationElement.IsOffscreenProperty, AutomationElement.IsEnabledProperty);
        Automation.AddAutomationEventHandler(TextPattern.TextChangedEvent, r, TreeScope.Subtree, (o, e) => { Interlocked.Increment(ref events); changed = true; }); }
      Automation.AddAutomationFocusChangedEventHandler((o, e) => { events++; changed = true; });
      var cr = new CacheRequest(); cr.TreeScope = TreeScope.Element; cr.AutomationElementMode = AutomationElementMode.None;
      foreach (var p in new[] { AutomationElement.NameProperty, AutomationElement.BoundingRectangleProperty, AutomationElement.ControlTypeProperty, AutomationElement.IsOffscreenProperty, AutomationElement.IsInvokePatternAvailableProperty, AutomationElement.IsKeyboardFocusableProperty }) cr.Add(p);
      var cond = new AndCondition(new PropertyCondition(AutomationElement.IsControlElementProperty, true), new PropertyCondition(AutomationElement.IsOffscreenProperty, false));
      while (DateTime.UtcNow < end) { changed = false;
        foreach (var r in roots) { var s = Stopwatch.StartNew(); try { using (cr.Activate()) found = r.FindAll(TreeScope.Descendants, cond).Count; } catch (Exception e) { L.WriteLine("scan: " + e.Message); } scans++; var ms = s.Elapsed.TotalMilliseconds; scanMs += ms; scanMax = Math.Max(scanMax, ms); }
        for (int z = 0; z < every && DateTime.UtcNow < end; z += 100) Thread.Sleep(100); }
    } catch (Exception e) { L.WriteLine("va: " + e); } }
    pt.Join(); lock (gaps) L.WriteLine("RESULT mode={0} secs={1} probes={2} stalls>200={3} unanswered={4} longest={5:n0} stalled={6:n0}ms scans={7} scanAvg={8:n0} scanMax={9:n0} found={10} events={11} winevents={12}", a[1], secs, probes, gaps.Count, un, gaps.Count > 0 ? gaps.Max() : 0, gaps.Sum(), scans, scans > 0 ? scanMs / scans : 0, scanMax, found, events, winev);
    Environment.Exit(0); } }
