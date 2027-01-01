"""Offline Angular and Nx controls. Run from a clean temporary npm project."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

SOURCE = """import {Component} from '@angular/core';
import {TuiButton} from '@taiga-ui/core';
@Component({
    imports: [TuiButton],
    template: '<button tuiButton size="m">Save</button>',
})
export class App {}
"""


MCP = """
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StdioClientTransport} from '@modelcontextprotocol/sdk/client/stdio.js';
const client = new Client({name: 'fixture', version: '1'});
try {
    await client.connect(new StdioClientTransport({
        command: process.argv[1], args: ['mcp', '--local-only', '--read-only'],
        env: {NG_CLI_ANALYTICS: 'false'},
    }));
    const result = await client.callTool({name: 'list_projects', arguments: {}});
    if (result.isError || !JSON.stringify(result.content).includes('fixture-app')) {
        throw Error('Missing fixture-app in list_projects');
    }
    console.log('CLI MCP list_projects OK');
} finally {
    await client.close();
}
"""


def verify(root):
    deps = root / "node_modules"
    tools = deps / ".bin"
    packages = ("@angular/core", "@angular/compiler-cli", "typescript", "nx", "@taiga-ui/core")
    versions = {p: json.loads((deps / p / "package.json").read_text())["version"] for p in packages}
    print(json.dumps(versions), flush=True)
    env = dict(os.environ, NX_DAEMON="false", NX_NO_CLOUD="true", NX_INTERACTIVE="false", NX_ISOLATE_PLUGINS="false",
               NG_CLI_ANALYTICS="false", FORCE_COLOR="0", PATH=str(tools) + os.pathsep + os.environ["PATH"])
    with tempfile.TemporaryDirectory(dir=root) as folder:
        workspace = Path(folder)
        (workspace / "nx.json").write_text("{}")
        (workspace / "package.json").write_text('{"name":"probe","private":true}')
        app = workspace / "app"
        app.mkdir()
        (app / "project.json").write_text(json.dumps({
            "name": "app", "targets": {"check": {"command": "ngc -p app/tsconfig.json"}}
        }))
        (app / "tsconfig.json").write_text(json.dumps({
            "compilerOptions": {"target": "ES2022", "module": "esnext", "moduleResolution": "bundler",
                                "strict": True, "noEmit": True, "skipLibCheck": True, "types": []},
            "angularCompilerOptions": {"strictTemplates": True}, "files": ["app.ts"]
        }))
        file = app / "app.ts"
        file.write_text(SOURCE)
        nx = subprocess.run([tools / "nx", "affected", "-t", "check", "--files=app/app.ts",
                             "--skip-nx-cache", "--output-style=static"], cwd=workspace, env=env,
                            stdout=subprocess.PIPE, text=True, timeout=90)
        if nx.returncode or "app:check" not in nx.stdout:
            raise RuntimeError(nx.stdout)
        print("Nx affected app:check OK")
        for source, diagnostic in [(SOURCE, None), (SOURCE.replace('size="m"', 'size="huge"'), "TS2322"),
                                   (SOURCE.replace("TuiButton", "TuiMissingButton"), "TS2724")]:
            file.write_text(source)
            result = subprocess.run([tools / "ngc", "-p", "app/tsconfig.json"], cwd=workspace,
                                    env=env, capture_output=True, text=True, timeout=60)
            output = result.stdout + result.stderr
            if diagnostic is None:
                if result.returncode:
                    raise RuntimeError(output)
            elif result.returncode == 0 or diagnostic not in output:
                raise RuntimeError(f"Expected {diagnostic}. Got {output}")
            print(diagnostic or "valid template", "OK")
        file.write_text(SOURCE)
        (workspace / "angular.json").write_text(json.dumps({
            "version": 1, "projects": {"fixture-app": {"root": "app", "projectType": "application"}}
        }))
        if (tools / "ng").is_file():
            subprocess.run(["node", "--input-type=module", "-e", MCP, tools / "ng"],
                           cwd=workspace, env=env, timeout=30, check=True)
        else:
            print("CLI MCP unavailable. Compiler controls only.")


if __name__ == "__main__":
    try:
        verify(Path.cwd())
    except FileNotFoundError as error:
        print("BLOCKED. Missing local dependency", error.filename)
        raise SystemExit(2)
