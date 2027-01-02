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
    filter,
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

// Second authored partition for #25. These cases are deliberately small and public.
task(
    'form-set-disabled',
    'Set a disabled control value while preserving its disabled state.',
    (edit) => edit.patchValue({name: 'N'}),
    (edit) => edit.patchValue({id: 9}),
    (edit) => edit.enable(),
    (edit) => {
        const g = new FormGroup({
            id: new FormControl({value: 1, disabled: true}),
            name: new FormControl('A'),
        });
        edit(g);
        return [g.controls.id.value, g.controls.id.disabled, g.value];
    },
    [9, true, {name: 'A'}],
);
task(
    'form-group-reset',
    'Reset the group to a saved object, not to an empty object.',
    (reset, saved) => reset(),
    (reset, saved) => reset(saved),
    (reset, saved) => reset({}),
    (apply) => {
        const g = new FormGroup({name: new FormControl('A'), age: new FormControl(1)});
        g.patchValue({name: 'B'});
        apply(g.reset.bind(g), {name: 'A', age: 2});
        return g.value;
    },
    {name: 'A', age: 2},
);
task(
    'form-only-self',
    'Update a child validity without recalculating an unrelated parent.',
    (update) => update(),
    (update) => update({onlySelf: true}),
    (update) => update({emitEvent: false}),
    (apply) => {
        const c = new FormControl('', Validators.required);
        const g = new FormGroup({c});
        let child = 0,
            parent = 0;
        c.statusChanges.subscribe(() => child++);
        g.statusChanges.subscribe(() => parent++);
        apply(c.updateValueAndValidity.bind(c));
        return [c.invalid, child, parent];
    },
    [true, 1, 0],
);
task(
    'form-add-array',
    'Add a control at the requested array position.',
    (a, c) => a.push(c),
    (a, c) => a.insert(1, c),
    (a, c) => a.insert(0, c),
    (add) => {
        const a = new FormArray([new FormControl('A'), new FormControl('C')]);
        add(a, new FormControl('B'));
        return a.value;
    },
    ['A', 'B', 'C'],
);
task(
    'form-remove-name',
    'Remove the named control and leave the other control intact.',
    (g) => g.removeControl('other'),
    (g) => g.removeControl('name'),
    (g) => g.reset({other: 'B'}),
    (remove) => {
        const g = new FormGroup({
            name: new FormControl('A'),
            other: new FormControl('B'),
        });
        remove(g);
        return g.value;
    },
    {other: 'B'},
);
task(
    'form-patch-array',
    'Patch only the second row of a form array.',
    (a) => a.setValue([{v: 'X'}, {v: 'Y'}]),
    (a) => a.at(1).patchValue({v: 'Y'}),
    (a) => a.at(0).patchValue({v: 'Y'}),
    (patch) => {
        const a = new FormArray([
            new FormGroup({v: new FormControl('A')}),
            new FormGroup({v: new FormControl('B')}),
        ]);
        patch(a);
        return a.value;
    },
    [{v: 'A'}, {v: 'Y'}],
);
task(
    'form-validator-compose',
    'Keep both validators when adding a new rule.',
    (c) => c.setValidators(Validators.required),
    (c) => c.addValidators(Validators.required),
    (c) => c.clearValidators(),
    (apply) => {
        const c = new FormControl('a', Validators.minLength(2));
        apply(c);
        c.updateValueAndValidity();
        return [c.invalid, c.errors];
    },
    [true, {minlength: {requiredLength: 2, actualLength: 1}}],
);
task(
    'form-disable-event',
    'Disable the control and emit the disabled status once.',
    (change) => change({emitEvent: false}),
    (change) => change(),
    (change) => {
        change();
        change({onlySelf: true});
    },
    (apply) => {
        const c = new FormControl('A');
        let n = 0;
        c.statusChanges.subscribe(() => n++);
        apply(c.disable.bind(c));
        return [c.disabled, n];
    },
    [true, 1],
);
task(
    'form-enable-event',
    'Enable a disabled control and emit the enabled status once.',
    (change) => change({emitEvent: false}),
    (change) => change(),
    (change) => {
        change();
        change({onlySelf: true});
    },
    (apply) => {
        const c = new FormControl({value: 'A', disabled: true});
        let n = 0;
        c.statusChanges.subscribe(() => n++);
        apply(c.enable.bind(c));
        return [c.enabled, n];
    },
    [true, 1],
);
task(
    'form-pristine-group',
    'Mark a group pristine and its child pristine after save.',
    (mark) => mark.markAsTouched(),
    (mark) => {
        mark.markAsPristine();
        mark.controls.c.markAsPristine();
    },
    (mark) => mark.markAsUntouched(),
    (apply) => {
        const g = new FormGroup({c: new FormControl('A')});
        g.markAllAsDirty();
        apply(g);
        return [g.pristine, g.controls.c.pristine];
    },
    [true, true],
);

task(
    'signal-set-copy',
    'Set a fresh object so a computed value observes the new field.',
    (set) => set({value: 1}),
    (set) => set({value: 2}),
    (set) => set({value: 0}),
    (apply) => {
        const s = signal({value: 1});
        const c = computed(() => s().value);
        const before = c();
        apply(s.set.bind(s));
        return [before, c()];
    },
    [1, 2],
);
task(
    'signal-update-key',
    'Update one key without dropping the other keys.',
    (update) => update((x) => ({count: x.count + 1})),
    (update) => update((x) => ({...x, count: x.count + 1})),
    (update) => update((x) => ({...x, count: 0})),
    (apply) => {
        const s = signal({count: 1, label: 'ok'});
        apply(s.update.bind(s));
        return s();
    },
    {count: 2, label: 'ok'},
);
task(
    'signal-computed-filter',
    'Recompute a filtered list after the query changes.',
    (make) => computed(() => make().items),
    (make) => computed(() => make().items.filter((x) => x.includes(make().query))),
    (make) => computed(() => make().items.filter((x) => !x.includes(make().query))),
    (create) => {
        const state = signal({items: ['ab', 'cd'], query: 'c'});
        const c = create(state);
        return c();
    },
    ['cd'],
);
task(
    'signal-effect-dependency',
    'Read the latest value from the dependency when called again.',
    (read) => {
        const value = read();
        return () => value;
    },
    (read) => read,
    (read) => () => read() + 1,
    (apply) => {
        const s = signal(1);
        const read = () => s();
        const view = apply(read);
        const a = view();
        s.set(2);
        return [a, view()];
    },
    [1, 2],
);
task(
    'signal-linked-fallback',
    'Use the first item as the linked selection fallback.',
    (make) => linkedSignal(() => make().at(-1)),
    (make) => linkedSignal(() => make()[0]),
    (make) => signal(make()[0]),
    (create) => {
        const source = signal(['a', 'b']);
        const selected = create(source);
        selected.set('b');
        source.set(['c', 'd']);
        return selected();
    },
    'c',
);
task(
    'signal-array-insert',
    'Insert a value immutably at the requested index.',
    (s) => s.update((xs) => xs.concat('b')),
    (s) => s.update((xs) => [...xs.slice(0, 1), 'b', ...xs.slice(1)]),
    (s) => s.update((xs) => ['b', ...xs]),
    (apply) => {
        const s = signal(['a', 'c']);
        apply(s);
        return s();
    },
    ['a', 'b', 'c'],
);
task(
    'signal-array-replace',
    'Replace the row with id 2 and preserve row 1.',
    (s) => s.update((xs) => xs),
    (s) => s.update((xs) => xs.map((x) => (x.id === 2 ? {...x, name: 'B'} : x))),
    (s) => s.update((xs) => xs.map((x) => ({...x, name: 'B'}))),
    (apply) => {
        const s = signal([
            {id: 1, name: 'A'},
            {id: 2, name: 'X'},
        ]);
        apply(s);
        return s();
    },
    [
        {id: 1, name: 'A'},
        {id: 2, name: 'B'},
    ],
);
task(
    'signal-equal-reference',
    'Do not mutate the existing array reference during an update.',
    (s) =>
        s.update((xs) => {
            xs.push(2);
            return xs;
        }),
    (s) => s.update((xs) => [...xs, 2]),
    (s) => s.set([1]),
    (apply) => {
        const s = signal([1]);
        const before = s();
        apply(s);
        return [before, s(), before === s()];
    },
    [[1], [1, 2], false],
);
task(
    'signal-conditional',
    'Use the selected branch and update when the flag changes.',
    (make) => signal((make() as any).flag ? (make() as any).yes : (make() as any).no),
    (make) =>
        computed(() => ((make() as any).flag ? (make() as any).yes : (make() as any).no)),
    (make) =>
        computed(() => ((make() as any).flag ? (make() as any).no : (make() as any).yes)),
    (create) => {
        const state = signal({flag: false, yes: 'Y', no: 'N'});
        const v = create(state);
        const a = v();
        state.update((x) => ({...x, flag: true}));
        return [a, v()];
    },
    ['N', 'Y'],
);
task(
    'signal-nested-copy',
    'Update a nested preference without losing the user object.',
    (update) => update((x) => ({settings: {dark: true}})),
    (update) => update((x) => ({...x, settings: {...x.settings, dark: true}})),
    (update) => update((x) => ({...x, settings: {dark: false}})),
    (apply) => {
        const s = signal({user: 'A', settings: {dark: false}});
        apply(s.update.bind(s));
        return s();
    },
    {user: 'A', settings: {dark: true}},
);
task(
    'signal-computed-count',
    'Count only enabled rows.',
    (make) => computed(() => make().length),
    (make) => computed(() => make().filter((x) => x.enabled).length),
    (make) => computed(() => make().filter((x) => !x.enabled).length),
    (create) => create(signal([{enabled: true}, {enabled: false}, {enabled: true}]))(),
    2,
);

task(
    'inject-self',
    'Read the child provider and reject a parent-only lookup.',
    (read) => inject(token),
    (read) => inject(token, {skipSelf: true}),
    (read) => inject(absent, {optional: true}),
    (apply) => {
        const parent = Injector.create({providers: [{provide: token, useValue: 'P'}]});
        const child = Injector.create({
            parent,
            providers: [{provide: token, useValue: 'C'}],
        });
        return runInInjectionContext(child, () => apply(token));
    },
    'P',
);
task(
    'inject-host-value',
    'Preserve a provided empty string instead of applying a fallback.',
    (read) => inject(token) || 'fallback',
    (read) => inject(token),
    (read) => inject(token, {skipSelf: true, optional: true}) ?? 'fallback',
    (apply) =>
        runInInjectionContext(
            Injector.create({providers: [{provide: token, useValue: ''}]}),
            () => apply(token),
        ),
    '',
);
task(
    'inject-optional-null',
    'Return null when the optional token is absent.',
    (read) => inject(absent, {optional: true}) || 'missing',
    (read) => inject(absent, {optional: true}),
    (read) => inject(absent, {optional: true}) || 0,
    (apply) =>
        runInInjectionContext(Injector.create({providers: []}), () => apply(absent)),
    null,
);
task(
    'inject-factory-dependency',
    'Create a service from the injected dependency.',
    (make) => ({name: 'fixed'}),
    (make) => ({name: make().name + '-ready'}),
    (make) => ({name: make().name}),
    (create) => {
        const i = Injector.create({
            providers: [{provide: token, useValue: {name: 'store'}}],
        });
        return runInInjectionContext(i, () => create(() => inject(token)));
    },
    {name: 'store-ready'},
);
task(
    'inject-existing',
    'Alias a token to the existing class instance.',
    (alias, C) => ({provide: alias, useClass: C}),
    (alias, C) => ({provide: alias, useExisting: C}),
    (alias, C) => ({provide: alias, useFactory: () => new C()}),
    (make) => {
        class Store {
            value = 1;
        }
        const i = Injector.create({providers: [Store, make(token, Store)]});
        return i.get(token) === i.get(Store);
    },
    true,
);
task(
    'inject-parent-token',
    'Use the parent configuration while keeping the child default.',
    (read) => inject(token),
    (read) => inject(token, {skipSelf: true}),
    (read) => inject(token, {self: true}),
    (apply) => {
        const p = Injector.create({providers: [{provide: token, useValue: 'parent'}]});
        const c = Injector.create({
            parent: p,
            providers: [{provide: token, useValue: 'child'}],
        });
        return runInInjectionContext(c, () => apply(token));
    },
    'parent',
);

task(
    'http-params-delete',
    'Delete only one repeated parameter value.',
    (edit) => edit.delete('q'),
    (edit) => edit.delete('q', 'old'),
    (edit) => edit.delete('q', 'new'),
    (apply) => {
        const p = new HttpParams().append('q', 'old').append('q', 'new');
        return apply(p).getAll('q');
    },
    ['new'],
);
task(
    'http-params-set-number',
    'Replace a numeric parameter with its new value.',
    (edit) => edit.append('page', 2),
    (edit) => edit.set('page', 2),
    (edit) => edit.set('page', 1),
    (apply) => apply(new HttpParams().set('page', 1)).get('page'),
    '2',
);
task(
    'http-header-delete',
    'Remove only the authorization header.',
    (edit) => edit.delete('trace'),
    (edit) => edit.delete('authorization'),
    (edit) => edit.delete('authorization').delete('trace'),
    (apply) => {
        const h = apply(new HttpHeaders({authorization: 'x', trace: '1'}));
        return [h.has('authorization'), h.get('trace')];
    },
    [false, '1'],
);
task(
    'http-header-case',
    'Replace a header case-insensitively.',
    (edit) => edit.append('X-Mode', 'new'),
    (edit) => edit.set('X-Mode', 'new'),
    (edit) => edit.set('X-Other', 'new'),
    (apply) => apply(new HttpHeaders({'x-mode': 'old'})).getAll('x-mode'),
    ['new'],
);
task(
    'http-params-order',
    'Preserve the order of repeated filters while appending one.',
    (edit) => edit.set('filter', 'c'),
    (edit) => edit.append('filter', 'c'),
    (edit) => edit.append('filter', 'a'),
    (apply) =>
        apply(new HttpParams().append('filter', 'a').append('filter', 'b')).getAll(
            'filter',
        ),
    ['a', 'b', 'c'],
);

task(
    'rxjs-map-index',
    'Map each item to its one-based position.',
    () => map((x: number) => x),
    () => map((x: number, i: number) => x + i + 1),
    () => map((x: number, i: number) => x + i),
    (op) => {
        const out = [];
        of(10, 10)
            .pipe(op())
            .subscribe((x) => out.push(x));
        return out;
    },
    [11, 12],
);
task(
    'rxjs-filter-active',
    'Keep only active records.',
    () => map((x) => x),
    () => filter((x: any) => x.active),
    () => map(() => null),
    (op) => {
        const out = [];
        of({active: true}, {active: false})
            .pipe(op())
            .subscribe((x) => out.push(x));
        return out;
    },
    [{active: true}],
);
task(
    'rxjs-merge-order',
    'Merge two synchronous streams and retain all values.',
    (op) => concatMap(op),
    (op) => mergeMap(op),
    (op) => switchMap(op),
    requests,
    [1, 2, 3, 4],
);
task(
    'rxjs-concat-order',
    'Queue inner streams in source order.',
    (op) => mergeMap(op),
    (op) => concatMap(op),
    (op) => switchMap(op),
    requests,
    [1, 3, 4],
);
task(
    'rxjs-switch-latest',
    'Keep only values from the latest inner stream.',
    (op) => mergeMap(op),
    (op) => switchMap(op),
    (op) => concatMap(op),
    requests,
    [1, 2, 4],
);
task(
    'rxjs-start-seed',
    'Emit the seed before source values.',
    () => map((x) => x),
    () => startWith('seed'),
    () => startWith('other'),
    values,
    ['seed', 1, 1, 2, 1],
);
task(
    'rxjs-scan-count',
    'Accumulate the number of events.',
    () => map(() => 1),
    () => scan((count: number) => count + 1, 0),
    () => scan((count: number) => count, 0),
    values,
    [1, 2, 3, 4],
);
task(
    'rxjs-distinct-consecutive',
    'Drop only consecutive duplicate strings.',
    () => distinct(),
    () => distinctUntilChanged(),
    () => skip(2),
    values,
    [1, 2, 1],
);
task(
    'rxjs-take-until',
    'Stop a stream when the notifier emits.',
    (s, d) => s.pipe(take(1)),
    (s, d) => s.pipe(takeUntil(d)),
    (s, d) => s.pipe(skip(1)),
    (bind) => {
        const s = new Subject(),
            d = new Subject(),
            out = [];
        const sub = bind(s, d).subscribe((x) => out.push(x));
        s.next(1);
        s.next(2);
        d.next(true);
        s.next(3);
        return [out, sub.closed];
    },
    [[1, 2], true],
);
task(
    'rxjs-replay-size',
    'Replay exactly the latest two values to a late subscriber.',
    () => new Subject(),
    () => new ReplaySubject(2),
    () => new ReplaySubject(1),
    (make) => {
        const s = make(),
            out = [];
        s.next(1);
        s.next(2);
        s.next(3);
        s.subscribe((x) => out.push(x));
        return out;
    },
    [2, 3],
);
task(
    'rxjs-catch-inner',
    'Recover one inner failure and continue with the next action.',
    (s: any) => s.pipe(catchError(() => of(-1))),
    (s: any) => s.pipe(switchMap((x: any) => x.pipe(catchError(() => of(-1))))),
    (s: any) => s.pipe(switchMap((x: any) => x.pipe(catchError(() => of(0))))),
    (run) => {
        const out = [];
        run(
            of(
                of(1),
                throwError(() => new Error()),
                of(2),
            ),
        ).subscribe((x) => out.push(x));
        return out;
    },
    [1, -1, 2],
);
task(
    'rxjs-skip-header',
    'Skip the initial placeholder and keep all real values.',
    () => skip(2),
    () => skip(1),
    () => skip(0),
    values,
    [1, 2, 1],
);
task(
    'rxjs-repeat-last',
    'Emit the last state to a late subscriber and then future state.',
    () => new Subject(),
    () => new ReplaySubject(1),
    () => new ReplaySubject(2),
    (make) => {
        const s = make(),
            out = [];
        s.next('ready');
        s.next('loading');
        s.subscribe((x) => out.push(x));
        s.next('done');
        return out;
    },
    ['loading', 'done'],
);
task(
    'rxjs-scan-sum',
    'Sum every incoming amount from zero.',
    () => map((x) => x),
    () => scan((sum: number, x: number) => sum + x, 0),
    () => scan((sum: number, x: number) => sum - x, 0),
    values,
    [1, 2, 4, 5],
);
task(
    'rxjs-exhaust-submit',
    'Ignore a second active submission.',
    (op) => switchMap(op),
    (op) => exhaustMap(op),
    (op) => concatMap(op),
    requests,
    [1, 3],
);
task(
    'rxjs-concat-save',
    'Serialize save requests and preserve their order.',
    (op) => mergeMap(op),
    (op) => concatMap(op),
    (op) => exhaustMap(op),
    requests,
    [1, 3, 4],
);
task(
    'rxjs-throw-fallback',
    'Replace a failed source with one fallback value.',
    () => of(0),
    () => of(-1),
    () => of(1),
    (make) => {
        const out = [];
        make()
            .pipe(catchError(() => of(-1)))
            .subscribe((x) => out.push(x));
        return out;
    },
    [-1],
);
task(
    'form-value-event',
    'Emit the new control value after the edit.',
    (edit) => edit.setValue('old'),
    (edit) => edit.setValue('new'),
    (edit) => edit.reset(),
    (apply) => {
        const c = new FormControl('A'),
            out = [];
        c.valueChanges.subscribe((x) => out.push(x));
        apply(c);
        return out;
    },
    ['new'],
);
