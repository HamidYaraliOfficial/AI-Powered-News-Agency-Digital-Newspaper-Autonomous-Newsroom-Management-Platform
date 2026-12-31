const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

function loadApi(fetchImpl, locks) {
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
    navigator: locks ? { locks } : undefined,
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


test("separate browser runtimes serialize refresh rotations with the origin Web Lock", async () => {
  let lockQueue = Promise.resolve();
  const lockNames = [];
  const locks = {
    request(name, callback) {
      lockNames.push(name);
      const operation = lockQueue.then(() => callback());
      lockQueue = operation.then(() => undefined, () => undefined);
      return operation;
    },
  };

  let currentRefreshToken = "refresh-0";
  let requestNumber = 0;
  const presentedTokens = [];
  const fetchImpl = async () => {
    const presented = currentRefreshToken;
    presentedTokens.push(presented);
    requestNumber += 1;
    await new Promise((resolve) => setTimeout(resolve, 10));

    if (presented !== currentRefreshToken) {
      return {
        ok: false,
        status: 401,
        json: async () => ({ detail: "Refresh token reuse detected" }),
      };
    }

    currentRefreshToken = "refresh-" + requestNumber;
    return {
      ok: true,
      status: 200,
      json: async () => ({
        access_token: "access-" + requestNumber,
        token_type: "bearer",
        expires_in: 600,
        user: {
          id: "shared-user",
          email: "reader@example.test",
          role: "reader",
          is_active: true,
        },
      }),
    };
  };

  // Each vm has its own module state (like a separate tab) but shares the
  // browser-origin lock manager and cookie jar represented by the fetch stub.
  const tabOne = loadApi(fetchImpl, locks);
  const tabTwo = loadApi(fetchImpl, locks);
  const [first, second] = await Promise.all([
    tabOne.refreshAccessToken(),
    tabTwo.refreshAccessToken(),
  ]);

  assert.equal(first.id, "shared-user");
  assert.equal(second.id, "shared-user");
  assert.equal(requestNumber, 2);
  assert.deepEqual(presentedTokens, ["refresh-0", "refresh-1"]);
  assert.deepEqual(lockNames, [
    "newsroom-auth-session-rotation",
    "newsroom-auth-session-rotation",
  ]);
});
