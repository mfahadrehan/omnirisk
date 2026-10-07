import express from "express";
import cors from "cors";

export const app = express();

app.use(cors());
app.use(express.json({ limit: "1mb" }));

app.get("/health", (_req, res) => {
  res.json({
    status: "ok",
    service: "omnirisk-backend",
    timestamp: new Date().toISOString(),
  });
});