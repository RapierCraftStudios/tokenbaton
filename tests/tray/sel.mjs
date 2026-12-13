// DOM selectors of the page's Decisions tray, in one place (from the page agent's report).
export const SEL = {
  tray: "#copdec",                        // the queue ("Waiting on you") at the top of the copilot panel
  fold: '#copwait [data-wait]',           // the "Waiting on you" bar: opens and folds the queue (localStorage baton.waitopen)
  badge: "#decbtn", badgeN: "#decbtn .decn",
  sheet: "#decsheet", sheetBody: "#decsheetb", sheetClose: '[data-dec="close"]',   // phone: #decbtn opens the sheet
  group: ".decg", item: ".deci",          // .deci[data-id][data-kind]; groups .decg[data-kind]
  later: '[data-dec="later"]',            // the row that lists snoozed ones (they are .deci.later)
  tileBody: ".decbox[data-dectile]",
  b: d => `[data-dec="${d}"]`,            // answer(data-o) send approve key(data-k) go dismiss snooze(data-until) unsnooze all edit save cancel
  rec: ".rec", recBadge: ".decrb", hl: ".dechl",
  upd: ".decupd", edited: ".decedit", retired: ".deci.retired", retReason: ".decret",
};
export const ITEM = id => `${SEL.item}[data-id="${id}"]`;
