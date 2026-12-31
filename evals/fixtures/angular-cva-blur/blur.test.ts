import assert from 'node:assert/strict';
import test from 'node:test';
import {JSDOM} from 'jsdom';

const dom = new JSDOM('<!doctype html><html><body></body></html>', {url: 'http://localhost'});
for (const key of ['window', 'document', 'Node', 'HTMLElement', 'Event', 'CustomEvent', 'navigator'] as const) {
    Object.defineProperty(globalThis, key, {
        configurable: true,
        value: key === 'window' ? dom.window : Reflect.get(dom.window, key),
    });
}

await import('@angular/compiler');
const {Component, forwardRef} = await import('@angular/core');
const {TestBed} = await import('@angular/core/testing');
const {BrowserTestingModule, platformBrowserTesting} = await import('@angular/platform-browser/testing');
const {FormControl, ReactiveFormsModule, NG_VALUE_ACCESSOR} = await import('@angular/forms');

TestBed.initTestEnvironment(BrowserTestingModule, platformBrowserTesting());

class CustomInput {
    value = '';
    disabled = false;
    touched = false;
    onChange = (_: string) => {};
    onTouched = () => {};

    writeValue(value: string): void {
        this.value = value;
    }
    registerOnChange(fn: (value: string) => void): void {
        this.onChange = fn;
    }
    registerOnTouched(fn: () => void): void {
        this.onTouched = fn;
    }
    setDisabledState(disabled: boolean): void {
        this.disabled = disabled;
    }
    input(value: string): void {
        this.value = value;
        this.onChange(value);
    }
    blur(): void {
        if (process.env.CVA_TOUCH === 'once' && this.touched) {
            return;
        }

        this.touched = true;
        this.onTouched();
    }
}

Component({
    selector: 'custom-input',
    template: '<input #field [value]="value" [disabled]="disabled" (input)="input(field.value)" (blur)="blur()">',
    providers: [{provide: NG_VALUE_ACCESSOR, useExisting: forwardRef(() => CustomInput), multi: true}],
})(CustomInput);

class Host {
    control = new FormControl('initial', {nonNullable: true, updateOn: 'blur'});
}

Component({
    imports: [CustomInput, ReactiveFormsModule],
    template: '<custom-input [formControl]="control" />',
})(Host);

function fixture() {
    const view = TestBed.createComponent(Host);
    view.detectChanges();
    const input = view.nativeElement.querySelector('input') as HTMLInputElement;
    const control = view.componentInstance.control;
    const values: string[] = [];
    const subscription = control.valueChanges.subscribe(value => values.push(value));

    return {
        control,
        values,
        edit(value: string) {
            input.value = value;
            input.dispatchEvent(new dom.window.Event('input', {bubbles: true}));
            view.detectChanges();
        },
        blur() {
            input.dispatchEvent(new dom.window.Event('blur'));
            view.detectChanges();
        },
        dispose() {
            subscription.unsubscribe();
            view.destroy();
            TestBed.resetTestingModule();
        },
    };
}

test('two edits are committed on their respective blurs, even after the first touch', () => {
    const f = fixture();
    try {
        f.edit('first');
        assert.equal(f.control.value, 'initial');
        f.blur();
        assert.equal(f.control.value, 'first');
        assert.equal(f.control.touched, true);
        f.edit('second');
        assert.equal(f.control.value, 'first');
        f.blur();
        assert.equal(f.control.value, 'second');
        assert.deepEqual(f.values, ['first', 'second']);
    } finally {
        f.dispose();
    }
});

test('reset permits a new touch and commit', () => {
    const f = fixture();
    try {
        f.edit('first');
        f.blur();
        f.control.reset();
        assert.equal(f.control.touched, false);
        f.edit('after reset');
        f.blur();
        assert.equal(f.control.value, 'after reset');
        assert.equal(f.control.touched, true);
        assert.deepEqual(f.values, ['first', 'initial', 'after reset']);
    } finally {
        f.dispose();
    }
});
