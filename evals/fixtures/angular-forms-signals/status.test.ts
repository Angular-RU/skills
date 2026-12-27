import '@angular/compiler';
import assert from 'node:assert/strict';
import test from 'node:test';
import {computed, Injector} from '@angular/core';
import {toSignal} from '@angular/core/rxjs-interop';
import {FormControl, FormGroup, Validators, type ValidationErrors} from '@angular/forms';
import {Subject} from 'rxjs';

test('derived validity follows asynchronous validation and disabled state', (t) => {
    let validation: Subject<ValidationErrors | null>;
    const form = new FormGroup({
        name: new FormControl('', {
            nonNullable: true,
            validators: Validators.required,
            asyncValidators: () => (validation = new Subject<ValidationErrors | null>()),
        }),
    });
    const injector = Injector.create({providers: []});
    t.after(() => injector.destroy());
    const status = toSignal(form.statusChanges, {injector, initialValue: form.status});
    const canSubmit =
        process.env.FORM_STATUS === 'snapshot'
            ? computed(() => form.valid)
            : computed(() => status() === 'VALID');

    assert.equal(canSubmit(), false);
    form.controls.name.setValue('available');
    assert.equal(form.status, 'PENDING');
    assert.equal(canSubmit(), false);
    validation!.next(null);
    validation!.complete();
    assert.equal(form.valid, true);
    assert.equal(canSubmit(), true);

    form.controls.name.setValue('duplicate');
    assert.equal(form.status, 'PENDING');
    assert.equal(canSubmit(), false);
    validation!.next({duplicate: true});
    validation!.complete();
    assert.equal(form.status, 'INVALID');
    assert.equal(canSubmit(), false);

    form.disable();
    assert.equal(form.status, 'DISABLED');
    assert.equal(canSubmit(), false);
    form.enable();
    assert.equal(form.status, 'PENDING');
    validation!.next(null);
    validation!.complete();
    assert.equal(canSubmit(), true);
});

test('silent writes need explicit notification and the subscription follows its owner', () => {
    const form = new FormGroup({
        name: new FormControl('', {nonNullable: true, validators: Validators.required}),
    });
    const injector = Injector.create({providers: []});
    const status = toSignal(form.statusChanges, {injector, initialValue: form.status});
    assert.equal(status(), 'INVALID');
    form.controls.name.setValue('available', {emitEvent: false});
    assert.equal(form.status, 'VALID');
    assert.equal(status(), 'INVALID');
    form.updateValueAndValidity();
    assert.equal(status(), 'VALID');
    injector.destroy();
    form.reset();
    assert.equal(form.status, 'INVALID');
    assert.equal(status(), 'VALID');
});
