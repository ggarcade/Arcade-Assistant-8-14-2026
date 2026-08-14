const path = require('node:path');

module.exports = {
  rootDir: path.resolve(__dirname, '..'),
  testEnvironment: 'jsdom',
  testEnvironmentOptions: {
    url: 'http://localhost/',
  },
  testMatch: [
    '<rootDir>/frontend/src/__tests__/ConsoleWizardPanel.test.jsx',
  ],
  moduleDirectories: [
    'node_modules',
    '<rootDir>/frontend/node_modules',
  ],
  extensionsToTreatAsEsm: ['.jsx'],
  moduleFileExtensions: ['js', 'jsx', 'json'],
  transform: {
    '^.+\\.(?:js|jsx|css)$': '<rootDir>/scripts/jest-esbuild-transform.cjs',
  },
  clearMocks: true,
  restoreMocks: true,
};
