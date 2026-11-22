/* Acme Portal — legacy frontend bundle (demo).
 * Contains the realistic mess of a front end that was partially migrated
 * from API v1 to v2. ShadowTrace must find the v1 paths hidden in here.
 */
(function () {
  "use strict";

  var BASE_URL = "/api";
  var API_KEY = "demo-key-not-real";
  var userId = getQueryParam("user") || 1;

  function getQueryParam(name) {
    var m = new RegExp("[?&]" + name + "=([^&]*)").exec(location.search);
    return m && decodeURIComponent(m[1]);
  }

  function getJson(url) {
    return fetch(url, { headers: { "X-API-Key": API_KEY } })
      .then(function (r) { return r.json(); });
  }

  /* --- current, documented v2 API --- */
  getJson("/api/v2/users").then(renderUserTable);
  getJson("/api/v2/status").then(showStatus);

  /* --- legacy v1 calls nobody removed during the migration ---
   *    These endpoints are NOT in the official API documentation. */
  $.ajax({ url: BASE_URL + "/v1/users", method: "GET", success: renderLegacy });
  axios.get(`/api/v1/users/${userId}`).then(renderLegacyDetail);
  fetch(BASE_URL + "/v1/admin/backup").then(cacheBackup);

  /* old ops scripts still ping the ancient v0 and a leftover debug endpoint */
  fetch("/api/v0/status").then(checkAncient);
  fetch("/api/v1/debug/config").then(showDebug);

  /* --- planned v3 endpoint: referenced in code but does NOT exist ---
   *    The server answers every unknown /api/* path with a decoy 200 page,
   *    so a naive scanner would report this as real. ShadowTrace's baseline
   *    comparison is supposed to reject it. */
  var futureEndpoint = `/api/v3/secret`;

  /* --- noise that must NOT be extracted as API endpoints --- */
  var logo = "/static/img/logo.png";
  var help = "/support/how-to";
  document.getElementById("logo").src = logo;
  document.getElementById("help").href = "javascript:void(0)";

  function renderUserTable() {}
  function showStatus() {}
  function renderLegacy() {}
  function renderLegacyDetail() {}
  function cacheBackup() {}
})();
