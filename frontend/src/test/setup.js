import '@testing-library/jest-dom/vitest'

// Recharts needs ResizeObserver, which the test browser (jsdom) does not have.
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
}
