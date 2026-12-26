/* Everything is loaded: open the page in the address bar. */
"use strict";

api("/api/version").then(v => { state.demo = v.demo; }).catch(() => {}).finally(() => { route(); refreshBadges(); });
