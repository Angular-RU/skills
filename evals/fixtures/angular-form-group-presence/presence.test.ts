import '@angular/compiler';
import assert from 'node:assert/strict';
import test from 'node:test';
import {FormControl, FormGroup} from '@angular/forms';

function fixture() {
    const form = new FormGroup<{title: FormControl<string>; note?: FormControl<string>}>({
        title: new FormControl('Title', {nonNullable: true}),
        note: new FormControl({value: 'old', disabled: true}, {nonNullable: true}),
    });
    const removeNote = () => {
        if (process.env.CONTROL_PRESENCE === 'enabled' ? form.contains('note') : form.get('note')) {
            form.removeControl('note');
        }
    };

    return {form, removeNote};
}

test('removing a disabled optional field removes it from the raw payload', () => {
    const {form, removeNote} = fixture();
    assert.equal(form.contains('note'), false);
    assert.ok(form.get('note'));
    removeNote();
    assert.deepEqual(form.getRawValue(), {title: 'Title'});
});

test('adding a field after removal registers the new control', () => {
    const {form, removeNote} = fixture();
    removeNote();
    const note = new FormControl('new', {nonNullable: true});
    form.addControl('note', note);
    assert.equal(form.controls.note, note);
    assert.equal(form.getRawValue().note, 'new');
});

test('removing an enabled or missing field is safe', () => {
    const {form, removeNote} = fixture();
    form.controls.note!.enable();
    removeNote();
    assert.equal(form.get('note'), null);
    removeNote();
    assert.deepEqual(form.getRawValue(), {title: 'Title'});
});
