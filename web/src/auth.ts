// Accounts live in Neon Auth (managed Better Auth). The browser reaches it on our own origin
// (/neon-auth/*, see vercel.json and vite.config.ts) so its session cookie stays first-party.

const load = async () => {
  const { createAuthClient } = await import("@neon/auth");
  return createAuthClient(`${window.location.origin}/neon-auth`);
};
let client: ReturnType<typeof load> | undefined;
const auth = () => (client ??= load());

type Result = { error?: { message?: string } | null };

function check<T extends Result>(result: T): T {
  if (result.error) throw new Error(result.error.message || "The account service rejected that request.");
  return result;
}

export async function signUpWithEmail(name: string, email: string, password: string) {
  check(await (await auth()).signUp.email({ name, email, password }));
}

export async function signInWithEmail(email: string, password: string) {
  check(await (await auth()).signIn.email({ email, password }));
}

/** Leaves the page for Google; the app restores the session when the browser comes back. */
export async function signInWithGoogle() {
  const back = `${window.location.origin}/${window.location.hash.startsWith("#/sign-in") ? window.location.hash : "#/sign-in"}`;
  check(await (await auth()).signIn.social({ provider: "google", callbackURL: back, errorCallbackURL: back }));
}

export async function requestPasswordReset(email: string) {
  const redirectTo = new URL("/?reset=1", window.location.origin).href;
  check(await (await auth()).requestPasswordReset({ email, redirectTo }));
}

export async function resetPassword(token: string, newPassword: string) {
  check(await (await auth()).resetPassword({ token, newPassword }));
}

export async function accountSignedIn() {
  return !!check(await (await auth()).getSession()).data?.user;
}

export async function accountToken() {
  const { data } = check(await (await auth()).token());
  if (!data?.token) throw new Error("Your session has ended. Sign in again.");
  return data.token;
}

export async function accountSignOut() {
  check(await (await auth()).signOut());
}
