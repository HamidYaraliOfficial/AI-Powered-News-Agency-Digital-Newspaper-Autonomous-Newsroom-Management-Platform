const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function loadApi(fetchImpl) {
  const source = readFileSync(join(__dirname, "..", "lib", "api.ts"), "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
    },
  }).outputText;

  const module = { exports: {} };
  const context = vm.createContext({
    module,
    exports: module.exports,
    require,
    process: { env: {} },
    document: { cookie: "csrf_token=test-csrf-token" },
    Headers,
    fetch: fetchImpl,
  });
  vm.runInContext(compiled, context, { filename: "api.js" });
  return module.exports;
}

test("parallel refresh requests in one frontend runtime share one rotation", async () => {
  let fetchCalls = 0;
  let sentOptions;

  const api = loadApi(async (_url, options) => {
    fetchCalls += 1;
    sentOptions = options;
    await new Promise((resolve) => setTimeout(resolve, 20));
    return {
      ok: true,
      status: 200,
      json: async () => ({
        access_token: "test-access-token",
        token_type: "bearer",
        expires_in: 600,
        user: {
          id: "user-1",
          email: "reader@example.test",
          role: "reader",
          is_active: true,
        },
      }),
    };
  });

  const [first, second, third] = await Promise.all([
    api.refreshAccessToken(),
    api.refreshAccessToken(),
    api.refreshAccessToken(),
  ]);

  assert.equal(fetchCalls, 1, "only one refresh request should reach the API");
  assert.equal(sentOptions.credentials, "include");
  assert.equal(sentOptions.headers.get("X-CSRF-Token"), "test-csrf-token");
  assert.equal(first.id, "user-1");
  assert.equal(second.id, "user-1");
  assert.equal(third.id, "user-1");
});
