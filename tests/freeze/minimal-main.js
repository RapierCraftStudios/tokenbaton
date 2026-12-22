// the smallest Electron shell that shows a page: is it baton's main.js, or Electron with this page?
const {app, BrowserWindow} = require("electron"); app.setPath("userData", app.getPath("appData") + "\\baton-min");
app.whenReady().then(() => new BrowserWindow({width: 1880, height: 1000}).loadURL(process.env.FREEZE_URL));
