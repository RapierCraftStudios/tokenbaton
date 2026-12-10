// baton's Excalidraw bundle: what the Sketch panel needs, nothing more (bin/sketch/build.sh)
import {createElement} from "react";
import {createRoot} from "react-dom/client";
import {Excalidraw, convertToExcalidrawElements, exportToBlob, restoreElements} from "@excalidraw/excalidraw";
import "@excalidraw/excalidraw/index.css";

// mount(el, props) -> {render(props), unmount(), api()}; props go to <Excalidraw> as they are
export function mount(el, props) {
  const root = createRoot(el);
  let api = null;
  const render = p => root.render(createElement(Excalidraw, {...p, excalidrawAPI: a => { api = a; p.onApi?.(a); }}));
  render(props);
  return {render, unmount: () => root.unmount(), api: () => api};
}
export {convertToExcalidrawElements, exportToBlob, restoreElements};
