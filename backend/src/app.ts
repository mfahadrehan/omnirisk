import express from "express";
import cors from "cors";
import fs from "node:fs";
import { config } from "./config";
import { applicationsRouter } from "./routes/applications";
import { authRouter } from "./routes/auth";
import { adminRouter } from "./routes/admin";
import { errorHandler, notFound } from "./http";

export const app = express();

fs.mkdirSync(config.uploadDir, { recursive: true });

app.use(cors());
app.use(express.json({ limit: "1mb" }));

app.get("/health", (_req, res) => {
  res.json({
    status: "ok",
    service: "omnirisk-backend",
    timestamp: new Date().toISOString(),
  });
});

// Uploaded files are served so the Python services can download them (contract 1.3).
// Names are random UUIDs and the extension comes from the detected type. Local demo only:
// there is no authentication on this route.
app.use(
  "/uploads",
  express.static(config.uploadDir, {
    index: false,
    dotfiles: "deny",
    setHeaders: (res) => res.setHeader("X-Content-Type-Options", "nosniff"),
  }),
);

app.use("/api/auth", authRouter);
app.use("/api/admin", adminRouter);
app.use("/api/applications", applicationsRouter);

app.use(notFound);
app.use(errorHandler);
