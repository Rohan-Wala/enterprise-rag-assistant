// Turns a failed fetch response into a message for the person using the page.
export async function errorFromResponse(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { error?: string };
    if (body.error) return body.error;
  } catch {
    // fall through to the generic message
  }
  return `The server answered HTTP ${res.status}.`;
}
