import '@angular/compiler';
import assert from 'node:assert/strict';
import test from 'node:test';
import {FormArray, FormControl, FormGroup} from '@angular/forms';

function row(id: string, quantity: number) {
    return new FormGroup({
        id: new FormControl({value: id, disabled: true}, {nonNullable: true}),
        quantity: new FormControl(quantity, {nonNullable: true}),
    });
}

function fixture() {
    const rows = new FormArray([row('A', 10), row('B', 20), row('C', 30)]);
    const ids = ['A', 'B', 'C'];
    const payload = () =>
        process.env.ROW_IDENTITY === 'index'
            ? rows.value.map((value, index) => ({id: ids[index], quantity: value.quantity}))
            : rows.controls
                  .filter((control) => control.enabled)
                  .map((control) => ({
                      id: control.controls.id.value,
                      quantity: control.controls.quantity.value,
                  }));

    return {rows, payload};
}

test('disabling a row never shifts the identity of editable rows', () => {
    const {rows, payload} = fixture();
    rows.at(0).disable();
    rows.at(1).controls.quantity.setValue(25);
    assert.deepEqual(rows.value, [{quantity: 25}, {quantity: 30}]);
    assert.deepEqual(rows.getRawValue(), [
        {id: 'A', quantity: 10},
        {id: 'B', quantity: 25},
        {id: 'C', quantity: 30},
    ]);
    assert.deepEqual(payload(), [{id: 'B', quantity: 25}, {id: 'C', quantity: 30}]);
});

test('a disabled FormArray exposes its values but must not submit excluded rows', () => {
    const {rows, payload} = fixture();
    rows.disable();
    assert.equal(rows.disabled, true);
    assert.equal(rows.value.length, 3);
    assert.deepEqual(payload(), []);
});

test('reenabling a row restores only that row to the payload', () => {
    const {rows, payload} = fixture();
    rows.disable();
    rows.at(1).controls.quantity.enable();
    rows.at(1).controls.quantity.setValue(27);
    assert.equal(rows.enabled, true);
    assert.deepEqual(payload(), [{id: 'B', quantity: 27}]);
});
