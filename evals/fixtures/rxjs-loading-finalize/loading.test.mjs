import assert from 'node:assert/strict';
import test from 'node:test';
import {catchError, defer, finalize, of, switchMap, tap} from 'rxjs';
import {TestScheduler} from 'rxjs/testing';

function latestRequest(input, request, setLoading) {
    const upstream = process.env.LOADING_ORDER === 'upstream';
    const source = upstream ? input.pipe(tap(() => setLoading(true))) : input;

    return source.pipe(
        switchMap((query) =>
            defer(() => {
                if (!upstream) setLoading(true);
                return request(query);
            }).pipe(
                catchError(() => of('error')),
                finalize(() => setLoading(false)),
            ),
        ),
    );
}

test('replacing a request keeps loading true for the new active request', () => {
    const scheduler = new TestScheduler((actual, expected) => assert.deepEqual(actual, expected));
    scheduler.run(({hot, cold, expectObservable, expectSubscriptions}) => {
        let loading = false;
        const input = hot('a---b------|');
        const a = cold('------a|');
        const b = cold('------b|');
        const result = latestRequest(input, (query) => query === 'a' ? a : b, (value) => {
            loading = value;
        });

        expectObservable(result).toBe('----------b|');
        expectSubscriptions(a.subscriptions).toBe('^---!');
        expectSubscriptions(b.subscriptions).toBe('----^------!');
        scheduler.schedule(() => assert.equal(loading, true), 1);
        // A's teardown ran at frame 4, B is still pending.
        scheduler.schedule(() => assert.equal(loading, true), 5);
        scheduler.schedule(() => assert.equal(loading, false), 12);
    });
});

test('synchronous errors, asynchronous errors and later success clear loading', () => {
    const scheduler = new TestScheduler((actual, expected) => assert.deepEqual(actual, expected));
    scheduler.run(({hot, cold, expectObservable}) => {
        let loading = false;
        const result = latestRequest(hot('a---b---c---|'), (query) => {
            if (query === 'a') throw Error('sync failure');
            return query === 'b' ? cold('--#') : cold('--c|');
        }, (value) => {
            loading = value;
        });

        expectObservable(result).toBe('e-----e---c-|', {e: 'error', c: 'c'});
        scheduler.schedule(() => assert.equal(loading, false), 1);
        scheduler.schedule(() => assert.equal(loading, true), 5);
        scheduler.schedule(() => assert.equal(loading, false), 7);
        scheduler.schedule(() => assert.equal(loading, true), 9);
        scheduler.schedule(() => assert.equal(loading, false), 12);
    });
});

test('unsubscribing the owner clears loading without a late result', () => {
    const scheduler = new TestScheduler((actual, expected) => assert.deepEqual(actual, expected));
    scheduler.run(({hot, cold, expectObservable, expectSubscriptions}) => {
        let loading = false;
        const request = cold('------x|');
        const result = latestRequest(hot('a----------|'), () => request, (value) => {
            loading = value;
        });

        expectObservable(result, '---!').toBe('---');
        expectSubscriptions(request.subscriptions).toBe('^--!');
        scheduler.schedule(() => assert.equal(loading, true), 1);
        scheduler.schedule(() => assert.equal(loading, false), 4);
    });
});
