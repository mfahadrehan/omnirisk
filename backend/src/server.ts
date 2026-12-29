import { app } from "./app";
import { config } from "./config";

const server = app.listen(config.port, () => {
  console.log(`OmniRisk backend running on http://localhost:${config.port}`);
});

// Without this, a busy port (an old backend still running) would look like a normal start.
server.on("error", (err) => {
  console.error(`Cannot listen on port ${config.port}: ${err.message}`);
  process.exit(1);
});
