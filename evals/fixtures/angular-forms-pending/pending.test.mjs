import '@angular/compiler';
import assert from 'node:assert/strict';
import test from 'node:test';
import {FormControl, FormGroup} from '@angular/forms';
import {Subject} from 'rxjs';

test('submit waits for completed successful validation', () => {
    let validation;
    const form = new FormGroup({
        name: new FormControl('duplicate', {
            nonNullable: true,
            asyncValidators: () => (validation = new Subject()),
        }),
    });
    const submissions = [];
    function submit() {
        // Negative control replaces the positive validity check.
        const allowed = process.env.SUBMIT_GUARD === 'invalid' ? !form.invalid : form.valid;
        if (allowed) submissions.push(form.getRawValue());
    }
    assert.equal(form.status, 'PENDING');
    assert.equal(form.invalid, false);
    assert.equal(form.valid, false);
    submit();
    validation.next({duplicate: true});
    validation.complete();
    assert.equal(form.status, 'INVALID');
    submit();
    form.controls.name.setValue('available');
    assert.equal(form.status, 'PENDING');
    submit();
    validation.next(null);
    validation.complete();
    assert.equal(form.status, 'VALID');
    submit();
    form.disable();
    assert.equal(form.status, 'DISABLED');
    submit();
    assert.deepEqual(submissions, [{name: 'available'}]);
});
