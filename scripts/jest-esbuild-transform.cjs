const crypto = require('node:crypto');
const path = require('node:path');
const { transformSync, version: esbuildVersion } = require(
  path.resolve(__dirname, '..', 'frontend', 'node_modules', 'esbuild')
);

const TRANSFORM_OPTIONS = {
  jsx: 'automatic',
  sourcemap: 'inline',
  target: 'node18',
};

module.exports = {
  process(sourceText, sourcePath, transformOptions) {
    const format = transformOptions.supportsStaticESM ? 'esm' : 'cjs';
    if (sourcePath.endsWith('.css')) {
      return {
        code: format === 'esm' ? 'export default {};' : 'module.exports = {};',
      };
    }

    const { code } = transformSync(sourceText, {
      ...TRANSFORM_OPTIONS,
      format,
      loader: sourcePath.endsWith('.jsx') ? 'jsx' : 'js',
      sourcefile: sourcePath,
    });
    return { code };
  },

  getCacheKey(sourceText, sourcePath, transformOptions) {
    return crypto
      .createHash('sha256')
      .update(esbuildVersion)
      .update(JSON.stringify(TRANSFORM_OPTIONS))
      .update(String(transformOptions.supportsStaticESM))
      .update(sourcePath)
      .update(sourceText)
      .update(transformOptions.configString || '')
      .digest('hex');
  },
};
