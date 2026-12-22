"use client";

import { Fragment, type ReactNode } from "react";

/**
 * A small, safe Markdown renderer for Munchi's answers. It builds React elements (never raw HTML), so
 * text from a model cannot inject markup. Supports headings, paragraphs, lists, fenced code with light
 * syntax highlighting, inline code, bold, italic, links (http/https and site paths only) and [n] citations.
 */

const KEYWORDS = new Set(
  "def class return import from as if elif else for while in not and or None True False async await with try except finally raise lambda yield const let var function export default interface type extends new this null undefined true false public private select insert update delete where join on group by order limit create table".split(" "),
);

function highlight(code: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(#[^\n]*|\/\/[^\n]*|--[^\n]*)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_][A-Za-z0-9_]*)\b/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(code))) {
    if (m.index > last) out.push(code.slice(last, m.index));
    const [text, comment, str, num, word] = m;
    if (comment) out.push(<span key={i++} className="text-[#8a8fa3] italic">{text}</span>);
    else if (str) out.push(<span key={i++} className="text-[#2f8f5b]">{text}</span>);
    else if (num) out.push(<span key={i++} className="text-[#c2410c]">{text}</span>);
    else if (word && KEYWORDS.has(word.toLowerCase())) out.push(<span key={i++} className="font-semibold text-[#7c3aed]">{text}</span>);
    else out.push(text);
    last = m.index + text.length;
  }
  if (last < code.length) out.push(code.slice(last));
  return out;
}

function safeHref(href: string): string | null {
  if (/^https?:\/\//i.test(href)) return href;
  if (/^\/(?!\/)[\w\-./?=&#%]*$/.test(href)) return href;
  return null;
}

export function inline(text: string, keyBase = "i"): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*|_[^_\s][^_]*_)|(\[[^\]]+\]\([^)\s]+\))|(\[\d{1,2}\])/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    const k = `${keyBase}-${i++}`;
    if (m[1]) out.push(<code key={k} className="rounded-md bg-[#fff1e6] px-1.5 py-0.5 font-mono text-[0.85em] text-[#9a3412]">{t.slice(1, -1)}</code>);
    else if (m[2]) out.push(<strong key={k} className="font-bold">{inline(t.slice(2, -2), k)}</strong>);
    else if (m[3]) out.push(<em key={k}>{inline(t.slice(1, -1), k)}</em>);
    else if (m[4]) {
      const [, label, href] = /\[([^\]]+)\]\(([^)\s]+)\)/.exec(t) ?? [];
      const safe = href ? safeHref(href) : null;
      out.push(
        safe ? (
          <a key={k} href={safe} className="font-semibold text-[#e2553b] underline underline-offset-2" target={safe.startsWith("http") ? "_blank" : undefined} rel="noopener noreferrer">
            {label}
          </a>
        ) : (
          label
        ),
      );
    } else if (m[5]) {
      out.push(
        <sup key={k} className="mx-0.5 rounded-full bg-[#ece6ff] px-1.5 py-px text-[0.68em] font-bold text-[#5b47c4]" title={`Source ${t.slice(1, -1)}`}>
          {t.slice(1, -1)}
        </sup>,
      );
    }
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let key = 0;
  while (i < lines.length) {
    const line = lines[i];
    const fence = /^```(\w*)\s*$/.exec(line.trim());
    if (fence) {
      const code: string[] = [];
      i++;
      while (i < lines.length && !/^```\s*$/.test(lines[i].trim())) code.push(lines[i++]);
      i++;
      blocks.push(
        <pre key={key++} className="my-2 overflow-x-auto rounded-xl bg-[#fffaf3] p-3 text-[12.5px] leading-relaxed ring-1 ring-[#f3dcc7]">
          {fence[1] && <span className="mb-1 block text-[10px] font-bold uppercase tracking-wider text-[#b0886a]">{fence[1]}</span>}
          <code className="font-mono">{highlight(code.join("\n"))}</code>
        </pre>,
      );
      continue;
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(line);
    if (heading) {
      blocks.push(<p key={key++} className="mt-2 font-display font-extrabold">{inline(heading[2], `h${key}`)}</p>);
      i++;
      continue;
    }
    if (/^\s*([-*•]|\d+[.)])\s+/.test(line)) {
      const ordered = /^\s*\d+[.)]/.test(line);
      const items: string[] = [];
      while (i < lines.length && /^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*•]|\d+[.)])\s+/, ""));
      const List = ordered ? "ol" : "ul";
      blocks.push(
        <List key={key++} className={ordered ? "my-1.5 list-decimal space-y-1 pl-5" : "my-1.5 list-disc space-y-1 pl-5 marker:text-[#ff8a6b]"}>
          {items.map((it, j) => (
            <li key={j}>{inline(it, `l${key}-${j}`)}</li>
          ))}
        </List>,
      );
      continue;
    }
    if (!line.trim()) {
      i++;
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^```/.test(lines[i].trim()) && !/^(#{1,3})\s/.test(lines[i]) && !/^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) para.push(lines[i++]);
    blocks.push(
      <p key={key++} className="my-1.5">
        {para.map((p, j) => (
          <Fragment key={j}>
            {j > 0 && <br />}
            {inline(p, `p${key}-${j}`)}
          </Fragment>
        ))}
      </p>,
    );
  }
  return <div className="text-[14px] leading-relaxed [&>*:first-child]:mt-0">{blocks}</div>;
}
