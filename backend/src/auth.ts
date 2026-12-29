import type { RequestHandler } from "express";
import jwt from "jsonwebtoken";
import type { Role, User } from "@prisma/client";
import { prisma } from "./db";
import { config } from "./config";
import { HttpError } from "./http";

export type AuthUser = {
  id: string;
  email: string;
  name: string;
  role: Role;
  underwriterCode: string | null;
};

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace Express {
    interface Request {
      user?: AuthUser;
    }
  }
}

export function toAuthUser(u: Pick<User, "id" | "email" | "name" | "role" | "underwriterCode">): AuthUser {
  return { id: u.id, email: u.email, name: u.name, role: u.role, underwriterCode: u.underwriterCode };
}

// The token carries only the user id (subject) and role. requireAuth re-reads the user from the
// database on every request, so a deleted user or a changed role takes effect immediately.
export function signToken(user: Pick<User, "id" | "role">): string {
  return jwt.sign({ role: user.role }, config.auth.jwtSecret, {
    subject: user.id,
    expiresIn: config.auth.jwtExpiresIn as jwt.SignOptions["expiresIn"],
    algorithm: "HS256",
  });
}

// Reads "Authorization: Bearer <token>". 401 codes: unauthenticated, token_expired, invalid_token.
export const requireAuth: RequestHandler = async (req, _res, next) => {
  const header = req.headers.authorization ?? "";
  const match = /^Bearer (.+)$/.exec(header);
  if (!match) throw new HttpError(401, "unauthenticated", "log in to continue");

  let userId: string;
  try {
    const payload = jwt.verify(match[1]!, config.auth.jwtSecret, { algorithms: ["HS256"] });
    userId = typeof payload === "object" && typeof payload.sub === "string" ? payload.sub : "";
  } catch (err) {
    if (err instanceof jwt.TokenExpiredError) {
      throw new HttpError(401, "token_expired", "your session has expired, log in again");
    }
    throw new HttpError(401, "invalid_token", "invalid session, log in again");
  }
  if (!userId) throw new HttpError(401, "invalid_token", "invalid session, log in again");

  const user = await prisma.user.findUnique({ where: { id: userId } });
  if (!user) throw new HttpError(401, "invalid_token", "invalid session, log in again");
  req.user = toAuthUser(user);
  next();
};

// Use after requireAuth. Example: requireRole("ADMIN", "UNDERWRITER").
export function requireRole(...roles: Role[]): RequestHandler {
  return (req, _res, next) => {
    if (!req.user) throw new HttpError(401, "unauthenticated", "log in to continue");
    if (!roles.includes(req.user.role)) {
      throw new HttpError(403, "forbidden", "your role is not allowed to do this");
    }
    next();
  };
}
