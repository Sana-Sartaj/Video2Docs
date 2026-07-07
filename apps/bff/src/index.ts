import { loadConfig } from './config.js';
import { buildServer } from './server.js';

const env = loadConfig();
const app = buildServer(env);

app
  .listen({ port: env.PORT, host: '0.0.0.0' })
  .then(() => app.log.info(`bff listening on port ${env.PORT}`))
  .catch((error: unknown) => {
    app.log.error(error);
    process.exit(1);
  });
