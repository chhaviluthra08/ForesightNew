/** Keep post-login navigation inside this app. */
export function safeNextPath(value: string | null | undefined) {
  if (!value) return "/workspace";
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return "/workspace";
  }
  if (value.startsWith("/login")) return "/workspace";
  return value;
}
