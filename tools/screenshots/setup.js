// Prepares the screenshot Home Assistant (see README.md): waits until it answers, onboards it with the user
// test / test-pass-1234 and adds Nortif with the fake Control's token and its one station.
// Usage: node setup.js [base url, default http://127.0.0.1:18124]
const BASE = process.argv[2] || 'http://127.0.0.1:18124';
const CLIENT = `${BASE}/`;
const TOKEN = 'nt_test_0123456789abcdef'; // the fake Control's made-up token (tests/fake_control.py)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function call(path, options = {}) {
  const res = await fetch(BASE + path, options);
  const text = await res.text();
  try {
    return { status: res.status, body: JSON.parse(text) };
  } catch {
    return { status: res.status, body: text };
  }
}

(async () => {
  for (let i = 0; i < 120; i++) {
    const ready = await fetch(`${BASE}/api/onboarding`).catch(() => null);
    if (ready?.ok) break;
    await sleep(2000);
  }
  const user = await call('/api/onboarding/users', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      client_id: CLIENT,
      name: 'Test',
      username: 'test',
      password: 'test-pass-1234',
      language: 'en',
    }),
  });
  if (user.status !== 200) throw new Error(`onboarding answered ${user.status}: is this a fresh configuration?`);
  const token = await call('/auth/token', {
    method: 'POST',
    headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'authorization_code', code: user.body.auth_code, client_id: CLIENT }),
  });
  const auth = { authorization: `Bearer ${token.body.access_token}`, 'content-type': 'application/json' };
  for (const step of ['core_config', 'analytics']) {
    await call(`/api/onboarding/${step}`, { method: 'POST', headers: auth, body: '{}' });
  }
  await call('/api/onboarding/integration', {
    method: 'POST',
    headers: auth,
    body: JSON.stringify({ client_id: CLIENT, redirect_uri: `${BASE}/?auth_callback=1` }),
  });
  let flow = await call('/api/config/config_entries/flow', {
    method: 'POST',
    headers: auth,
    body: JSON.stringify({ handler: 'nortif', show_advanced_options: false }),
  });
  flow = await call(`/api/config/config_entries/flow/${flow.body.flow_id}`, {
    method: 'POST',
    headers: auth,
    body: JSON.stringify({ token: TOKEN }),
  });
  const stations = flow.body.data_schema?.find((f) => f.name === 'stations')?.selector?.select?.options || [];
  flow = await call(`/api/config/config_entries/flow/${flow.body.flow_id}`, {
    method: 'POST',
    headers: auth,
    body: JSON.stringify({ stations: stations.map((o) => o.value) }),
  });
  console.log('Nortif:', flow.body.type, flow.body.title);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
