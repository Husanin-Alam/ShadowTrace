/* Fixture: front-end code in the styles the extractor must handle. */
const BASE_URL = "/api";

fetch("/api/v2/users").then(render);
axios.get('/api/v2/status').then(show);
$.ajax({ url: BASE_URL + "/v1/users", method: "GET" });
axios.get(`/api/v1/users/${userId}`).then(renderDetail);
fetch(BASE_URL + "/v1/admin/backup");
const future = `/api/v3/secret`;

/* noise */
const logo = "/static/img/logo.png";
const helpPage = "/support/how-to";
const noop = "javascript:void(0)";
