function loopbackPort(key, fallback) {
  const port = Number(process.env[key] ?? fallback);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error(`Invalid port for ${key}`);
  }
  return `http://127.0.0.1:${port}`;
}

module.exports = {
  '/api/v1/**': { target: loopbackPort('GYMVISION_API_PORT', 8765), changeOrigin: true },
  '/capture-control/**': {
    target: loopbackPort('GYMVISION_LIVE_PORT', 8016),
    changeOrigin: true,
    pathRewrite: { '^/capture-control': '' }
  }
};
