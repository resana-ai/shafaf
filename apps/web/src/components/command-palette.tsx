"use client";

import { ArrowUpRight, Search } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@resana/ui/dialog";
import { Input } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { AppLink } from "./app-link";

type Destination = { href: string; label: string };
const subscribe = () => () => {};
const normalize = (text: string) =>
  text
    .toLowerCase()
    .replace(/ي/g, "ی")
    .replace(/ك/g, "ک")
    .replace(/[\u200c\s]/g, "");

/** A local filter over the same permitted pages as the signed-in navigation.
 * No searches, account details or arbitrary destinations leave the browser. */
export function CommandPalette({ items }: { items: Destination[] }) {
  const t = useTranslations();
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const previous = useRef<HTMLElement | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const links = useRef<HTMLUListElement>(null);

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if (
        open ||
        event.defaultPrevented ||
        event.isComposing ||
        event.keyCode === 229 ||
        event.repeat ||
        event.altKey ||
        event.shiftKey ||
        !(event.metaKey || event.ctrlKey) ||
        (event.key.toLowerCase() !== "k" && event.code !== "KeyK")
      )
        return;
      if (
        event.target instanceof Element &&
        event.target.closest("input,textarea,select,[role=textbox],[contenteditable]:not([contenteditable=false])")
      )
        return;
      if (document.querySelector('[role="dialog"],[role="alertdialog"],dialog[open]')) return;
      event.preventDefault();
      if (event.target instanceof Element && event.target.closest('[role="menu"]')) return;
      previous.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setOpen(true);
    }
    function onHistory() {
      previous.current = null;
      setQuery("");
      setOpen(false);
    }
    window.addEventListener("keydown", shortcut);
    if (open) window.addEventListener("popstate", onHistory);
    return () => {
      window.removeEventListener("keydown", shortcut);
      window.removeEventListener("popstate", onHistory);
    };
  }, [open]);

  if (!mounted) return null;
  const pages = [
    ...items,
    { href: "/me/settings", label: t("me.settings") },
    { href: "/salaries", label: t("nav.salaries") },
    { href: "/salaries/compare", label: t("salaries.compareTitle") },
    { href: "/companies", label: t("nav.companies") },
    { href: "/calculator", label: t("nav.calculator") },
  ].filter((page) => normalize(page.label).includes(normalize(query)));
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setQuery("");
      }}
    >
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="outline"
          className="mb-2 min-h-11 w-full justify-start"
          aria-keyshortcuts="Control+k Meta+k"
        >
          <Search aria-hidden />
          {t("nav.jump")}
          <kbd dir="ltr" className="ms-auto rounded border border-line px-1 text-xs text-muted">
            Ctrl K
          </kbd>
        </Button>
      </DialogTrigger>
      <DialogContent
        onOpenAutoFocus={(e) => {
          e.preventDefault();
          input.current?.focus();
        }}
        onCloseAutoFocus={(e) => {
          const target = previous.current;
          previous.current = null;
          if (target?.isConnected && target !== document.body) {
            e.preventDefault();
            target.focus();
          }
        }}
        onKeyDown={(e) => {
          if (e.nativeEvent.isComposing || e.keyCode === 229 || e.altKey || e.metaKey || e.shiftKey || e.ctrlKey)
            return;
          const entries = Array.from(links.current?.querySelectorAll("a") ?? []);
          if (!entries.length) return;
          if (e.key === "Enter" && e.target === input.current) {
            e.preventDefault();
            entries[0]?.click();
          } else if (
            (e.key === "ArrowDown" || e.key === "ArrowUp") &&
            (e.target === input.current || links.current?.contains(e.target as Node))
          ) {
            e.preventDefault();
            const controls = [input.current, ...entries];
            const next =
              controls.indexOf(document.activeElement as HTMLInputElement) + (e.key === "ArrowDown" ? 1 : -1);
            controls[(next + controls.length) % controls.length]?.focus();
          }
        }}
      >
        <DialogHeader>
          <DialogTitle>{t("nav.jump")}</DialogTitle>
          <DialogDescription>{t("nav.pageHint")}</DialogDescription>
        </DialogHeader>
        <Input
          type="search"
          autoComplete="off"
          aria-label={t("nav.findPage")}
          placeholder={t("nav.findPage")}
          ref={input}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {pages.length === 0 ? (
          <p role="status" className="mt-4 text-muted">
            {t("nav.noPage")}
          </p>
        ) : null}
        <ul ref={links} className="mt-3 max-h-[42dvh] space-y-1 overflow-y-auto px-1">
          {pages.map((page) => (
            <li key={page.href}>
              <AppLink
                href={page.href}
                prefetch={false}
                onClick={(e) => {
                  if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
                  previous.current = null;
                  setQuery("");
                  setOpen(false);
                }}
                className="flex min-h-11 items-center justify-between gap-2 rounded-md px-3 text-sm font-medium hover:bg-surface-2 focus-visible:bg-product-soft focus-visible:outline-offset-[-2px]"
              >
                {page.label}
                <ArrowUpRight aria-hidden className="size-4 shrink-0 text-muted rtl:-scale-x-100" />
              </AppLink>
            </li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  );
}
