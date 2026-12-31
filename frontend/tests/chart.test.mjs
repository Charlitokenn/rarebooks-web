import assert from 'node:assert/strict';
import test from 'node:test';
import { Fyo } from './helpers/fyo.mjs';
import {
  getAxisLabels,
  getCompactCurrencyFormat,
  skipMissing,
} from '../src/utils/chart.ts';

test('chart value ticks are compact on every screen; phones shorten months', () => {
  for (const isPhone of [false, true]) {
    const { x, y } = getAxisLabels('en-IN', isPhone);
    assert.equal(y.axisLabel.formatter(2500000), '25L');
    assert.equal(
      x?.axisLabel.formatter('2026-10'),
      isPhone ? 'Oct' : undefined
    );
  }
});

test('phone tiles show amounts compact, behind the currency symbol', () => {
  assert.equal(getCompactCurrencyFormat('en-IN', '₹')(123456.78), '₹ 1.2L');
  assert.equal(getCompactCurrencyFormat('en-US', '$')(950), '$ 950');
  assert.equal(getCompactCurrencyFormat('en-US')(12345678), '12.3M');
});

test('chart tooltips leave a series the row left empty blank, not an error', () => {
  // frappe-ui passes Number(undefined) for the empty series; money rejects NaN.
  const format = skipMissing((value) => {
    if (!Number.isFinite(value)) throw new Error(`invalid input '${value}'`);
    return `$ ${value}`;
  });
  assert.equal(format(Number(undefined)), '');
  assert.equal(format(Infinity), '');
  assert.equal(format(1200), '$ 1200');
});

test('the money format itself throws on an empty series, so the dashboard charts must wrap it', () => {
  const fyo = new Fyo();
  const money = (value) => fyo.format(value, 'Currency');
  assert.throws(() => money(NaN), /invalid input 'NaN'/);
  assert.equal(skipMissing(money)(NaN), '');
  assert.equal(skipMissing(money)(1200), money(1200));
});
