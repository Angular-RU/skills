# Angular toolchain controls

Run from a trusted checkout with Node 24.24. Install public dependencies in a disposable directory. The check itself uses local packages and starts Angular CLI MCP with read-only, local-only tools.

```sh
probe="$PWD/evals/angular/toolchain.py"
work=$(mktemp -d)
cd "$work"
npm install --ignore-scripts --no-audit --no-fund --save-exact nx@23.2.1 @taiga-ui/core@5.39.0 @angular/compiler-cli@22.0.0 @angular/compiler@22.0.0 @angular/core@22.0.0 @angular/forms@22.0.0 @angular/router@22.0.0 @angular/common@22.0.0 @angular/platform-browser@22.0.0 typescript@6.0.3 rxjs@7.8.2 @angular/cli@22.0.0 @modelcontextprotocol/sdk@1.29.0
python3 "$probe"
```

Nx must execute app:check for the changed component. Angular must accept the real button, reject the invalid size (TS2322) and reject the missing export (TS2724 on this version). CLI MCP must discover fixture-app. Without the CLI only the compiler and Nx checks run. Missing required packages return exit code 2. IDE integration requires a separate IDE session.
