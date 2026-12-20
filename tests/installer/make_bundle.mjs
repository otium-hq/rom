// Test helper: builds and stages a signed openclaw bundle: bundle.tar.gz, manifest.json, manifest.sig, ready.
// usage: node make_bundle.mjs <keydir> <staging> <version> [tamper]
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";

const [keydir, staging, version, tamper] = process.argv.slice(2);
fs.mkdirSync(keydir, { recursive: true });
const privPath = path.join(keydir, "bundle.key");
if (!fs.existsSync(privPath)) {
  const { privateKey, publicKey } = crypto.generateKeyPairSync("ed25519");
  fs.writeFileSync(privPath, privateKey.export({ type: "pkcs8", format: "pem" }));
  fs.writeFileSync(path.join(keydir, "bundle.pub"), publicKey.export({ type: "spki", format: "pem" }));
}
const src = fs.mkdtempSync("/tmp/src-");
fs.mkdirSync(path.join(src, "openclaw"));
fs.writeFileSync(path.join(src, "openclaw", "openclaw.mjs"), `console.log("openclaw ${version}");\n`);
fs.mkdirSync(staging, { recursive: true });
const bundle = path.join(staging, "bundle.tar.gz");
execFileSync("tar", ["-czf", bundle, "-C", src, "openclaw"]);
const bytes = fs.readFileSync(bundle);
const manifest = Buffer.from(JSON.stringify({
  name: "openclaw",
  version,
  sha256: crypto.createHash("sha256").update(bytes).digest("hex"),
  size: bytes.length,
}));
fs.writeFileSync(path.join(staging, "manifest.json"), manifest);
const sig = crypto.sign(null, manifest, fs.readFileSync(privPath));
fs.writeFileSync(path.join(staging, "manifest.sig"), sig.toString("base64"));
if (tamper === "bundle") fs.appendFileSync(bundle, "x");
if (tamper === "signature") fs.writeFileSync(path.join(staging, "manifest.sig"), Buffer.alloc(64).toString("base64"));
fs.writeFileSync(path.join(staging, "ready"), "");
