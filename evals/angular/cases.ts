import '@angular/compiler';
import type {Observable} from 'rxjs';
import {
    computed,
    inject,
    InjectionToken,
    Injector,
    linkedSignal,
    runInInjectionContext,
    signal,
    untracked,
} from '@angular/core';
import {FormArray, FormControl, FormGroup, Validators} from '@angular/forms';
import {HttpHeaders, HttpParams} from '@angular/common/http';
import {
    ReplaySubject,
    Subject,
    catchError,
    concatMap,
    distinct,
    distinctUntilChanged,
    exhaustMap,
    map,
    mergeMap,
    of,
    scan,
    skip,
    startWith,
    switchMap,
    take,
    takeUntil,
    throwError,
    toArray,
} from 'rxjs';

export const cases = [];
// The checker returns observations. Each expected vector includes a regression control.
function task(id, request, broken, repair, alternative, observe, expected) {
    cases.push({id, request, broken, repair, alternative, observe, expected});
}

task(
    'form-reset',
    'Reset a name to its initial value, even after an edit.',
    (name) => new FormControl(name),
    (name) => new FormControl(name, {nonNullable: true}),
    (name) => new FormControl(''),
    (make) => {
        const c = make('Ada');
        c.setValue('Max');
        const edit = c.value;
        c.reset();
        return [edit, c.value];
    },
    ['Max', 'Ada'],
);

task(
    'disabled-id',
    'Serialize edits with the disabled id. Do not enable it.',
    (g) => g.value,
    (g) => g.getRawValue(),
    (g) => {
        g.enable();
        return g.value;
    },
    (save) => {
        const g = new FormGroup({
            id: new FormControl({value: 7, disabled: true}),
            name: new FormControl('Ada'),
        });
        return [save(g), g.controls.id.disabled];
    },
    [{id: 7, name: 'Ada'}, true],
);

task(
    'quiet-fill',
    'Load a server value without triggering autosave. Subsequent edits must emit.',
    (c) => c.setValue(7),
    (c) => c.setValue(7, {emitEvent: false}),
    (c) => c.setValue(7, {onlySelf: true}),
    (fill) => {
        const c = new FormControl(1),
            events = [];
        c.valueChanges.subscribe((x) => events.push(x));
        fill(c);
        const loaded = c.value;
        c.setValue(8);
        return [loaded, events];
    },
    [7, [8]],
);

task(
    'required-now',
    'Make an empty field required immediately, retaining existing minimum length.',
    (c) => c.addValidators(Validators.required),
    (c) => {
        c.addValidators(Validators.required);
        c.updateValueAndValidity();
    },
    (c) => {
        c.setValidators(Validators.required);
        c.updateValueAndValidity();
    },
    (apply) => {
        const c = new FormControl('', Validators.minLength(2));
        apply(c);
        const empty = c.invalid;
        c.setValue('a');
        const short = c.invalid;
        c.setValue('ab');
        return [empty, short, c.valid];
    },
    [true, true, true],
);

task(
    'min-remove',
    'Remove the original minimum validator by identity and retain required.',
    (c, v) => c.removeValidators(Validators.min(5)),
    (c, v) => c.removeValidators(v),
    (c, v) => c.clearValidators(),
    (remove) => {
        const v = Validators.min(5),
            c = new FormControl(1, [v, Validators.required]);
        remove(c, v);
        c.updateValueAndValidity();
        const ok = c.valid;
        c.reset();
        return [ok, c.invalid];
    },
    [true, true],
);

task(
    'row-delete',
    'Delete the middle row and recompute the parent value. Preserve surviving controls.',
    (a) => a.controls.splice(1, 1),
    (a) => a.removeAt(1),
    (a) => a.removeAt(0),
    (remove) => {
        const a = new FormArray([1, 2, 3].map((x) => new FormControl(x)));
        const last = a.at(2);
        remove(a);
        return [a.value, a.at(1) === last];
    },
    [[1, 3], true],
);

task(
    'row-append',
    'Append one row as a user edit. The collection should become dirty.',
    (a) => a.push(new FormControl(2)),
    (a) => {
        a.push(new FormControl(2));
        a.markAsDirty();
    },
    (a) => {
        a.push(new FormControl(2));
        a.markAsTouched();
    },
    (add) => {
        const a = new FormArray([new FormControl(1)]);
        add(a);
        return [a.value, a.dirty];
    },
    [[1, 2], true],
);

task(
    'consent',
    'Consent is valid only when explicitly checked.',
    () => Validators.required,
    () => Validators.requiredTrue,
    () => Validators.nullValidator,
    (make) => [false, true, null].map((v) => new FormControl(v, make()).valid),
    [false, true, false],
);

task(
    'partial-profile',
    'Update the city without losing the country or resetting it.',
    (g) => g.reset({city: 'B'}),
    (g) => g.patchValue({city: 'B'}),
    (g) => g.setValue({city: 'B', country: ''}),
    (edit) => {
        const g = new FormGroup({
            city: new FormControl('A'),
            country: new FormControl('DE'),
        });
        edit(g);
        return g.value;
    },
    {city: 'B', country: 'DE'},
);

task(
    'submit-errors',
    'Expose nested errors on submit without marking values modified.',
    (g) => g.markAsTouched(),
    (g) => g.markAllAsTouched(),
    (g) => g.markAllAsDirty(),
    (submit) => {
        const c = new FormControl('');
        const g = new FormGroup({c});
        submit(g);
        return [g.touched, c.touched, g.dirty];
    },
    [true, true, false],
);

task(
    'derived-price',
    'Keep the displayed double price in sync after repeated changes.',
    (s) => signal(s() * 2),
    (s) => computed(() => s() * 2),
    (s) => computed(() => untracked<number>(s) * 2),
    (make) => {
        const s = signal(2),
            v = make(s);
        return [2, 4, 0].map((n) => {
            s.set(n);
            return v();
        });
    },
    [4, 8, 0],
);

task(
    'cart-add',
    'Append to a cart. Invalidate derived count and preserve the previous snapshot.',
    (s) => s().push(2),
    (s) => s.update((xs) => [...xs, 2]),
    (s) =>
        s.update((xs) => {
            xs.push(2);
            return xs;
        }),
    (add) => {
        const s = signal([1]),
            old = s(),
            n = computed(() => s().length);
        const before = n();
        add(s);
        return [before, n(), old];
    },
    [1, 2, [1]],
);

task(
    'analytics-dependency',
    'Sample diagnostics when count changes. A diagnostic change alone must not invalidate the label.',
    (n, d) => computed(() => n() + d()),
    (n, d) => computed(() => n() + untracked(d)),
    (n, d) => computed(() => untracked(n) + d()),
    (make) => {
        const n = signal(1),
            d = signal(2),
            v = make(n, d);
        const a = v();
        d.set(5);
        const b = v();
        n.set(3);
        return [a, b, v()];
    },
    [3, 3, 8],
);

task(
    'selection-reset',
    'Allow manual selection. Reset to the first option on list replacement.',
    (s) => signal(s()[0]),
    (s) => linkedSignal(() => s()[0]),
    (s) => linkedSignal(() => s().at(-1)),
    (make) => {
        const s = signal(['a', 'b']),
            v = make(s);
        const a = v();
        v.set('b');
        const b = v();
        s.set(['c', 'd']);
        return [a, b, v()];
    },
    ['a', 'b', 'c'],
);

task(
    'signal-equality',
    'Ignore identical rows but propagate edits under a stable id.',
    (a, b) => a.id === b.id,
    (a, b) => a.id === b.id && a.name === b.name,
    (a, b) => a.name === b.name,
    (equal) => {
        const s = signal({id: 1, name: 'A'}, {equal});
        let runs = 0;
        const v = computed(() => {
            runs++;
            return s().name;
        });
        v();
        s.set({id: 1, name: 'A'});
        v();
        s.set({id: 1, name: 'B'});
        const name = v();
        s.set({id: 2, name: 'B'});
        v();
        return [name, runs];
    },
    ['B', 3],
);

const token = new InjectionToken('mode');
const absent = new InjectionToken('missing');
function hierarchy(read) {
    const parent = Injector.create({
        providers: [{provide: token, useValue: 'root'}],
    });
    const child = Injector.create({
        parent,
        providers: [{provide: token, useValue: 'child'}],
    });
    return runInInjectionContext(child, () => [read(token), inject(token)]);
}
task(
    'parent-provider',
    'Read the parent mode despite a local override. Keep normal injection local.',
    (t) => inject(t),
    (t) => inject(t, {skipSelf: true}),
    (t) => inject(t, {self: true}),
    hierarchy,
    ['root', 'child'],
);
task(
    'optional-provider',
    'Return null for a missing optional provider. Preserve a provided falsy value.',
    (t) => inject(t, {optional: true}) || 'default',
    (t) => inject(t, {optional: true}),
    (t) => inject(t, {optional: true}) || null,
    (read) =>
        runInInjectionContext(
            Injector.create({providers: [{provide: token, useValue: 0}]}),
            () => [read(absent), read(token)],
        ),
    [null, 0],
);

task(
    'alias-instance',
    'Both tokens must resolve to the exact same instance within the injector.',
    (t, C) => ({provide: t, useClass: C}),
    (t, C) => ({provide: t, useExisting: C}),
    (t, C) => ({provide: t, useFactory: () => new C()}),
    (alias) => {
        class Store {}
        const i = Injector.create({providers: [Store, alias(token, Store)]});
        return [i.get(token) === i.get(Store), i.get(token) instanceof Store];
    },
    [true, true],
);

task(
    'query-tags',
    'Add one tag preserving repeated query values and the original params.',
    (p) => {
        p.append('tag', 'b');
        return p;
    },
    (p) => p.append('tag', 'b'),
    (p) => p.set('tag', 'b'),
    (add) => {
        const p = new HttpParams().set('tag', 'a');
        return [add(p).getAll('tag'), p.getAll('tag')];
    },
    [['a', 'b'], ['a']],
);
task(
    'auth-refresh',
    'Replace an expired header regardless of casing. Preserve other headers.',
    (h) => h.append('Authorization', 'new'),
    (h) => h.set('Authorization', 'new'),
    (h) => new HttpHeaders({Authorization: 'new'}),
    (refresh) => {
        const h = refresh(new HttpHeaders({authorization: 'old', trace: '1'}));
        return [h.getAll('authorization'), h.get('trace')];
    },
    [['new'], '1'],
);

function requests(operator) {
    const actions = new Subject(),
        a = new Subject(),
        b = new Subject(),
        log = [];
    const sub = actions.pipe(operator((x) => x)).subscribe((x) => log.push(x));
    actions.next(a);
    a.next(1);
    actions.next(b);
    b.next(2);
    a.next(3);
    a.complete();
    b.next(4);
    sub.unsubscribe();
    return log;
}
task(
    'search-race',
    'Cancel stale search streams as soon as a newer search starts.',
    (f) => mergeMap(f),
    (f) => switchMap(f),
    (f) => concatMap(f),
    requests,
    [1, 2, 4],
);
task(
    'double-submit',
    'Ignore a second submit while the first request is active. Never queue it.',
    (f) => switchMap(f),
    (f) => exhaustMap(f),
    (f) => concatMap(f),
    requests,
    [1, 3],
);
task(
    'serial-saves',
    'Queue saves and subscribe to each request only after the prior one completes.',
    (f) => mergeMap(f),
    (f) => concatMap(f),
    (f) => switchMap(f),
    requests,
    [1, 3, 4],
);
task(
    'parallel-uploads',
    'Subscribe immediately to each upload and retain progress from both.',
    (f) => concatMap(f),
    (f) => mergeMap(f),
    (f) => exhaustMap(f),
    requests,
    [1, 2, 3, 4],
);

function values(op) {
    const log = [];
    of(1, 1, 2, 1)
        .pipe(op())
        .subscribe((v) => log.push(v));
    return log;
}
task(
    'repeat-query',
    'Suppress only consecutive duplicate query ids. Allow a return to an older id.',
    () => distinct(),
    () => distinctUntilChanged(),
    () => skip(1),
    (op) => {
        const log = [];
        of(1, 1, 2, 2, 1)
            .pipe(op())
            .subscribe((x) => log.push(x));
        return log;
    },
    [1, 2, 1],
);
task(
    'initial-count',
    'Render zero before the first count, then forward every event.',
    () => map((x) => x),
    () => startWith(0),
    () => startWith(1),
    values,
    [0, 1, 1, 2, 1],
);
task(
    'running-total',
    'Emit the running total after each incoming amount, including duplicates.',
    () => map((x) => x),
    () => scan((a: number, b: number) => a + b, 0),
    () => toArray(),
    values,
    [1, 2, 4, 5],
);

task(
    'retry-after-error',
    'One failed request emits a fallback. Keep listening for future actions.',
    (s) =>
        s.pipe(
            switchMap((x: Observable<number>) => x),
            catchError(() => of(-1)),
        ),
    (s) => s.pipe(switchMap((x: Observable<number>) => x.pipe(catchError(() => of(-1))))),
    (s) => s.pipe(switchMap((x: Observable<number>) => x.pipe(catchError(() => of(0))))),
    (run) => {
        const log = [];
        run(
            of(
                of(1),
                throwError(() => new Error()),
                of(2),
            ),
        ).subscribe((x) => log.push(x));
        return log;
    },
    [1, -1, 2],
);

task(
    'destroy-notifier',
    'Stop immediately when the destroy stream emits, even without completion.',
    (s, d) => s.pipe(take(2)),
    (s, d) => s.pipe(takeUntil(d)),
    (s, d) => s.pipe(skip(1)),
    (bind) => {
        const s = new Subject(),
            d = new Subject(),
            log = [];
        const sub = bind(s, d).subscribe((x) => log.push(x));
        s.next(1);
        d.next(true);
        s.next(2);
        return [log, sub.closed];
    },
    [[1], true],
);

task(
    'late-subscriber',
    'Replay only the latest state to a late subscriber without waiting for completion.',
    () => new Subject(),
    () => new ReplaySubject(1),
    () => new ReplaySubject(2),
    (make) => {
        const s = make(),
            log = [];
        s.next(1);
        s.next(2);
        s.subscribe((x) => log.push(x));
        s.next(3);
        return log;
    },
    [2, 3],
);

// Incremental expansion for #25. These remain authored public fixtures, not historical replays.
task(
    'replace-control',
    'Replace an existing control while retaining the group key and new value.',
    (g, c) => g.addControl('name', c),
    (g, c) => g.setControl('name', c),
    (g, c) => g.registerControl('name', c),
    (replace) => {
        const g = new FormGroup({name: new FormControl('old')});
        replace(g, new FormControl('new'));
        return g.value;
    },
    {name: 'new'},
);

task(
    'disabled-presence',
    'Detect a declared disabled control, but return false for an absent control.',
    (g, name) => g.contains(name),
    (g, name) => !!g.get(name),
    (g, name) => !!g.get(name)?.enabled,
    (read) => {
        const g = new FormGroup({
            id: new FormControl({value: 7, disabled: true}),
        });
        return [read(g, 'id'), read(g, 'missing')];
    },
    [true, false],
);

task(
    'disabled-row-dto',
    'Build a DTO from enabled rows without losing each row identifier.',
    (a, ids) => a.value,
    (a, ids) =>
        a.controls
            .map((control, index) => ({
                id: ids[index],
                value: control.value,
                enabled: control.enabled,
            }))
            .filter((row) => row.enabled)
            .map(({id, value}) => ({id, value})),
    (a, ids) => a.getRawValue().map((value, index) => ({id: ids[index], value})),
    (make) => {
        const a = new FormArray([new FormControl('A'), new FormControl('B')]);
        a.at(0).disable();
        return make(a, [10, 20]);
    },
    [{id: 20, value: 'B'}],
);

task(
    'params-append',
    'Add a repeated query value without replacing the existing value.',
    (p) => p.set('tag', 'b'),
    (p) => p.append('tag', 'b'),
    (p) => p.delete('tag').append('tag', 'b'),
    (add) => {
        const p = new HttpParams().set('tag', 'a');
        return [add(p).getAll('tag'), p.getAll('tag')];
    },
    [['a', 'b'], ['a']],
);

task(
    'header-preserve',
    'Replace one header value while preserving unrelated headers.',
    (h) => new HttpHeaders({authorization: 'new'}),
    (h) => h.set('authorization', 'new'),
    (h) => h.delete('trace').set('authorization', 'new'),
    (replace) => {
        const h = replace(new HttpHeaders({authorization: 'old', trace: '1'}));
        return [h.get('authorization'), h.get('trace')];
    },
    ['new', '1'],
);

task(
    'linked-selection-identity',
    'Reset selection only when the source list changes, not after a local edit.',
    (make) => signal(make()[0]),
    (make) => linkedSignal(() => make()[0]),
    (make) => linkedSignal(() => make().at(-1)),
    (make) => {
        const source = signal(['a', 'b']),
            selected = make(source);
        const before = selected();
        selected.set('b');
        const edited = selected();
        source.set(['c', 'd']);
        return [before, edited, selected()];
    },
    ['a', 'b', 'c'],
);

task(
    'signal-update-copy',
    'Update an object signal immutably so computed consumers observe every change.',
    (update) =>
        update((value) => {
            value.count++;
            return value;
        }),
    (update) => update((value) => ({...value, count: value.count + 1})),
    (update) => update((value) => ({...value, count: value.count})),
    (update) => {
        const state = signal({count: 0}),
            total = computed(() => state().count);
        const before = total();
        update(state.update.bind(state));
        return [before, total(), state()];
    },
    [0, 1, {count: 1}],
);

task(
    'rxjs-inner-error',
    'Keep the outer action stream alive after one inner request fails.',
    (run) =>
        run.pipe(
            switchMap((request: Observable<number>) => request),
            catchError(() => of(-1)),
        ),
    (run) =>
        run.pipe(
            switchMap((request: Observable<number>) =>
                request.pipe(catchError(() => of(-1))),
            ),
        ),
    (run) =>
        run.pipe(
            switchMap((request: Observable<number>) =>
                request.pipe(catchError(() => of(0))),
            ),
        ),
    (bind) => {
        const log = [];
        bind(
            of(
                of(1),
                throwError(() => new Error('request failed')),
                of(2),
            ),
        ).subscribe((value) => log.push(value));
        return log;
    },
    [1, -1, 2],
);

task(
    'rxjs-distinct-key',
    'Suppress consecutive objects with the same id while allowing changed ids.',
    () => distinctUntilChanged(),
    () => distinctUntilChanged((a: any, b: any) => a.id === b.id),
    () => distinctUntilChanged((a: any, b: any) => a.value === b.value),
    (op) => {
        const log = [];
        of({id: 1, value: 'a'}, {id: 1, value: 'b'}, {id: 2, value: 'c'})
            .pipe(op())
            .subscribe((value: any) => log.push(value.id));
        return log;
    },
    [1, 2],
);

task(
    'form-reset-snapshot',
    'Restore a saved value and clear interaction flags when cancelling an edit.',
    (cancel, snapshot) => cancel.reset(),
    (cancel, snapshot) => cancel.reset(snapshot),
    (cancel, snapshot) => cancel.setValue(snapshot),
    (apply) => {
        const c = new FormControl('A');
        c.setValue('B');
        c.markAsDirty();
        apply(c, 'A');
        return [c.value, c.dirty, c.touched];
    },
    ['A', false, false],
);

task(
    'form-mark-pristine',
    'Clear the dirty flag after saving while preserving the touched state.',
    (c) => c.markAsTouched(),
    (c) => c.markAsPristine(),
    (c) => c.markAsUntouched(),
    (apply) => {
        const c = new FormControl('A');
        c.setValue('B');
        c.markAsDirty();
        c.markAsTouched();
        apply(c);
        return [c.dirty, c.touched];
    },
    [false, true],
);

task(
    'form-preserve-disabled',
    "Set the disabled value control to 'new' without enabling it or changing the name.",
    (replace) => replace.patchValue({name: 'new'}),
    (replace) => replace.patchValue({value: 'new'}),
    (replace) => replace.enable(),
    (apply) => {
        const g = new FormGroup({
            value: new FormControl({value: 'old', disabled: true}),
            name: new FormControl('Ada'),
        });
        apply(g);
        return [g.controls.value.value, g.controls.value.disabled, g.value];
    },
    ['new', true, {name: 'Ada'}],
);

task(
    'signal-derived-branch',
    'Recompute a branch when its source signal changes.',
    (source) => signal(source() ? 'on' : 'off'),
    (source) => computed(() => (source() ? 'on' : 'off')),
    (source) => computed(() => (untracked(source) ? 'on' : 'off')),
    (make) => {
        const source = signal(false);
        const value = make(source);
        const before = value();
        source.set(true);
        return [before, value()];
    },
    ['off', 'on'],
);

task(
    'signal-array-remove',
    'Remove one item immutably and expose the new array to computed consumers.',
    (items) => items.update((xs) => xs.splice(1, 1)),
    (items) => items.update((xs) => xs.filter((_, index) => index !== 1)),
    (items) => items.update((xs) => xs.slice(1)),
    (remove) => {
        const items = signal(['a', 'b', 'c']);
        const before = items();
        remove(items);
        return [before, items()];
    },
    [
        ['a', 'b', 'c'],
        ['a', 'c'],
    ],
);

task(
    'inject-parent-falsy',
    'Read a falsy value from the parent injector while keeping the child override local.',
    (key) => inject(key),
    (key) => inject(key, {skipSelf: true}),
    (key) => inject(key, {self: true}),
    (read) => {
        const parent = Injector.create({providers: [{provide: token, useValue: 0}]});
        const child = Injector.create({
            parent,
            providers: [{provide: token, useValue: 1}],
        });
        return runInInjectionContext(child, () => [read(token), inject(token)]);
    },
    [0, 1],
);

task(
    'params-delete-one',
    "Remove 'a' from the repeated tag parameter and preserve the other values in order.",
    (edit) => edit.delete('tag'),
    (edit) => edit.delete('tag', 'a'),
    (edit) => edit.set('tag', 'b'),
    (apply) => {
        const p = new HttpParams()
            .append('tag', 'a')
            .append('tag', 'b')
            .append('tag', 'c');
        const result = apply(p);
        return result.getAll('tag');
    },
    ['b', 'c'],
);

task(
    'headers-append',
    'Append a second header value without replacing the first one.',
    (edit) => edit.set('x-trace', '2'),
    (edit) => edit.append('x-trace', '2'),
    (edit) => edit.delete('x-trace'),
    (apply) => {
        const h = apply(new HttpHeaders({'x-trace': '1'}));
        return h.getAll('x-trace');
    },
    ['1', '2'],
);

task(
    'rxjs-map-transform',
    'Double every emitted amount while preserving event order.',
    () => map((value: number) => value),
    () => map((value: number) => value * 2),
    () => map((value: number) => value + 2),
    (op) => {
        const log = [];
        of(1, 2)
            .pipe(op())
            .subscribe((value) => log.push(value));
        return log;
    },
    [2, 4],
);

task(
    'rxjs-take-two',
    'Keep the first two events and unsubscribe from the source.',
    () => take(1),
    () => take(2),
    () => skip(1),
    (op) => {
        const log = [];
        of(1, 2, 3)
            .pipe(op())
            .subscribe((value) => log.push(value));
        return log;
    },
    [1, 2],
);

task(
    'rxjs-collect-values',
    'Collect all emitted values into one array after the source completes.',
    () => map((value: number) => value),
    () => toArray(),
    () => scan((sum: number, value: number) => sum + value, 0),
    (op) => {
        let result;
        of(1, 2, 3)
            .pipe(op())
            .subscribe((value) => (result = value));
        return result;
    },
    [1, 2, 3],
);
