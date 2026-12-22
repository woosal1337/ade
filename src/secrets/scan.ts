export const TOKEN_PATTERN =
  /(AIza[0-9A-Za-z_-]{35}|glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{36}|hf_[A-Za-z0-9]{30,}|(?:sk|rk)_live_[A-Za-z0-9]{20,}|sk-ant-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9_-]{20,}|crsr_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}|cos_pat_[A-Za-z0-9_-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})/;

export const SENSITIVE_KEY =
  /(api[-_]?key|token|secret|password|passwd|credential|cookie|authorization|bearer|private[-_]?key|access[-_]?key)/i;

export const SCHEME_PREFIX = /^(Bearer|Basic|Token)\s+(\S.*)$/i;

export interface TokenFinding {
  readonly file: string;
  readonly line: number;
  readonly kind: string;
}

const KINDS: readonly (readonly [RegExp, string])[] = [
  [/^AIza/, "Google API key"],
  [/^glpat-/, "GitLab token"],
  [/^npm_/, "npm token"],
  [/^hf_/, "Hugging Face token"],
  [/^(sk|rk)_live_/, "Stripe key"],
  [/^sk-ant-/, "Anthropic key"],
  [/^sk-/, "API key"],
  [/^crsr_/, "Cursor key"],
  [/^(gh[pousr]_|github_pat_)/, "GitHub token"],
  [/^xox/, "Slack token"],
  [/^cos_pat_/, "Elliptic token"],
  [/^AKIA/, "AWS access key"],
  [/^-----BEGIN/, "private key"],
  [/^eyJ/, "JSON web token"],
];

function kindOf(match: string): string {
  return KINDS.find(([pattern]) => pattern.test(match))?.[1] ?? "token";
}

export function findTokens(text: string, file: string): TokenFinding[] {
  const findings: TokenFinding[] = [];
  const lines = text.split(/\r?\n/);
  for (const [index, line] of lines.entries()) {
    const match = TOKEN_PATTERN.exec(line);
    if (match?.[0] !== undefined) {
      findings.push({ file, line: index + 1, kind: kindOf(match[0]) });
    }
  }
  return findings;
}
