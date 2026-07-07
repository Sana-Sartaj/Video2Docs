import { describe, expect, it } from 'vitest';

import { ApiError, err, ok } from './index.js';

describe('Result helpers', () => {
  it('wraps a success value', () => {
    const result = ok(42);
    expect(result).toEqual({ ok: true, value: 42 });
  });

  it('wraps a failure value', () => {
    const error = new ApiError(404, 'not found');
    const result = err(error);
    expect(result).toEqual({ ok: false, error });
  });
});
