// Run against an isolated test board with tests/tray/lib.mjs and a private project folder.
// nice -n19 node tests/projcop/workspace.mjs <test base URL> <test project path>
import assert from "node:assert/strict";
import {launch} from "../tray/lib.mjs";

const [base, rule] = process.argv.slice(2);
assert.ok(rule && process.env.BATON_TEST_TOKEN);
const browser = await launch(base, process.env.BATON_TEST_TOKEN, {width:1440, height:900, tag:"workspace"});
const {ev, until, viewport} = browser;
const ready = async () => {
  await ev("copToggle(true); 1");
  assert.ok(await until("COP.open && COP.items && !COP.loading && draftFor().version != null"));
};
const edit = async text => {
  await ev(`$("#copin").value = ${JSON.stringify(text)}; $("#copin").dispatchEvent(new Event("input")); 1`);
  assert.ok(await until("!draftFor().dirty"));
};
try {
  await browser.goto();
  await ready();
  await edit("Main draft");
  await ev(`copOpenProject(${JSON.stringify(rule)}, "Workspace test"); 1`);
  assert.ok(await until("COP.cur && !COP.loading && draftFor().version != null"));
  assert.equal(await ev('$("#copin").value'), "");
  const project = await ev("COP.cur");
  await edit("Project draft");
  assert.equal(await ev("COP.cur"), project);
  await browser.goto();
  await ready();
  assert.equal(await ev("COP.cur"), project);
  assert.equal(await ev('$("#copin").value'), "Project draft");
  await ev('copSwitch(""); 1');
  await ready();
  assert.equal(await ev('$("#copin").value'), "Main draft");
  console.log("PASS switching and draft restoration after reload");
  await ev('api("/api/copilot/draft", {text:"Other device", version:draftFor().version})');
  await ev('editDraft("Local edit"); syncDraft()');
  assert.ok(await until('!$("#copconflict").hidden'));
  await ev('$("#coptheirs").click(); 1');
  assert.equal(await ev('$("#copin").value'), "Other device");
  console.log("PASS conflicting remote edit requires an explicit choice");
  for (const [width, height] of [[1440,900],[390,844],[390,410],[320,568],[360,700],[430,850]]) {
    await viewport(width, height, width < 700);
    await ev(`COP.items=Array.from({length:50},(_,i)=>({k:"you",t:"test "+i}));
      COP.stick=true; copDraw(); $("#copin").focus(); 1`);
    assert.ok(await until(`document.activeElement === $("#copin") && ["#copchat","#copsessions","#copinbox","#copin"].every(k => {
      const e=$(k), r=e.getBoundingClientRect();
      return r.width && r.height && r.bottom<=innerHeight+1 && e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
    }) && $("#cop").scrollWidth <= $("#cop").clientWidth + 1`), "navigation at " + width);
    assert.equal(await ev('$("#coplatest").getClientRects().length'), 0);
    await ev('$("#coplog").scrollTop=0; 1');
    assert.ok(await until('$("#coplatest").offsetHeight'));
    await ev('$("#coplatest").click(); 1');
    assert.ok(await until('!$("#coplatest").offsetHeight && COP.stick && $("#coplog").scrollTop + $("#coplog").clientHeight >= $("#coplog").scrollHeight-1'));
    if (width > 820) {
      await ev('$("#copfocus").click(); 1');
      assert.equal(await ev('$("#cop").getBoundingClientRect().width'), width);
      await ev('$("#copfocus").click(); 1');
      assert.ok(await ev('$("#cop").getBoundingClientRect().width < innerWidth'));
    }
    console.log("PASS", width, height, "navigation, focused composer, overflow and Latest");
  }
  await ev('$("#copcarry").click(); $("#ov [data-carry]").click(); 1');
  assert.ok(await until('COP.cur && $("#copin").value.startsWith("Project draft") && $("#copin").value.includes("Continue from Main") && !COP.busy'));
  console.log("PASS handoff appends to a draft and waits for review");
  await ev('api("/api/copilot/project", {op:"close", key:COP.cur})');
} finally { browser.close(); }
