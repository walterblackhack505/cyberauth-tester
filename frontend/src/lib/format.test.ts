import { describe, expect, it } from 'vitest'
import { checkStatusTone, scoreColor, scoreRating, sortBySeverity, totalFindings } from './format'

describe('format helpers', () => {
  it('rates scores', () => {
    expect(scoreRating(95)).toBe('Strong')
    expect(scoreRating(75)).toBe('Moderate')
    expect(scoreRating(45)).toBe('Weak')
    expect(scoreRating(10)).toBe('Critical')
    expect(scoreRating(null)).toBe('No data')
  })

  it('colours scores by band', () => {
    expect(scoreColor(90)).toBe('#22C55E')
    expect(scoreColor(60)).toBe('#F59E0B')
    expect(scoreColor(20)).toBe('#EF4444')
  })

  it('sorts findings by severity', () => {
    const sorted = sortBySeverity([{ severity: 'low' as const }, { severity: 'critical' as const }, { severity: 'medium' as const }])
    expect(sorted.map((s) => s.severity)).toEqual(['critical', 'medium', 'low'])
  })

  it('sums finding counts and maps tones', () => {
    expect(totalFindings({ high: 2, low: 3 })).toBe(5)
    expect(checkStatusTone('failed')).toBe('critical')
  })
})
