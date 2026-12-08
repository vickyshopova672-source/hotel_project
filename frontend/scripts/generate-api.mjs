// Regenerates the typed API client from the Django OpenAPI schema:
//   1. backend: manage.py spectacular  -> openapi/schema.yml
//   2. openapi-typescript              -> src/api/schema.d.ts
// Run after every backend API change:  npm run api:generate
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const backend = resolve(frontend, "..", "backend");
const schemaFile = join(frontend, "openapi", "schema.yml");
const typesFile = join(frontend, "src", "api", "schema.d.ts");

const venvPython =
  process.platform === "win32"
    ? join(backend, ".venv", "Scripts", "python.exe")
    : join(backend, ".venv", "bin", "python");
const python = process.env.PYTHON ?? (existsSync(venvPython) ? venvPython : "python");

mkdirSync(dirname(schemaFile), { recursive: true });

execFileSync(python, ["manage.py", "spectacular", "--validate", "--file", schemaFile], {
  cwd: backend,
  stdio: "inherit",
});

execFileSync(
  process.execPath,
  [join(frontend, "node_modules", "openapi-typescript", "bin", "cli.js"), schemaFile, "-o", typesFile],
  { cwd: frontend, stdio: "inherit" },
);
