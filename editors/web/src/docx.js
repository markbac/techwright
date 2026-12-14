// The Word viewer of techwright web: a .docx drawn in the page by docx-preview, with its layout, tables and
// pictures, and no conversion on the server. Its own bundle, docx.js, loaded only when a .docx is opened.

import { renderAsync } from "docx-preview";

window.techwrightDocx = {
  /** Draw the document in ``data`` (an ArrayBuffer or Blob) into ``container``. */
  render(data, container) {
    return renderAsync(data, container, null, {
      className: "docx", inWrapper: true, breakPages: true, ignoreLastRenderedPageBreak: true,
      renderHeaders: true, renderFooters: true, renderFootnotes: true, renderEndnotes: true,
      experimental: true, useBase64URL: true,  // pictures as data: addresses, not blob: ones the page may refuse
    });
  },
};
