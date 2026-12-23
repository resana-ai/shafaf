"use client";

import { Input } from "@resana/ui/input";
import { useEffect, useId, useRef, useState } from "react";
import { bff } from "@/lib/client";

export interface Pick {
  id: string;
  slug: string;
  label: string;
  size_band?: string | null;
}

interface Item {
  id: string;
  slug: string;
  title_fa?: string;
  title_en?: string;
  name_fa?: string;
  name_en?: string | null;
  size_band?: string | null;
}

/** Search-as-you-type over roles or companies (Persian letters, half-spaces and Finglish all match, as on the server). */
export function EntityPicker({
  kind,
  locale,
  value,
  onChange,
  placeholder,
  id,
  invalid,
  initialQuery = "",
}: {
  kind: "roles" | "companies";
  locale: "fa" | "en";
  value: Pick | null;
  onChange: (value: Pick | null) => void;
  placeholder?: string;
  id?: string;
  invalid?: boolean;
  initialQuery?: string;
}) {
  const [text, setText] = useState(value?.label ?? initialQuery);
  const [items, setItems] = useState<Item[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [composing, setComposing] = useState(false);
  const listId = useId();
  const list = useRef<HTMLUListElement>(null);
  const visible = open && !value && !composing && items.length > 0;

  useEffect(() => {
    if (value || composing || text.trim().length < 2) return;
    let current = true;
    const timer = setTimeout(async () => {
      const r = await bff<{ items: Item[] }>(`${kind}?q=${encodeURIComponent(text.trim())}&limit=8`);
      if (current) setItems(r.data?.items ?? []);
    }, 180);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [text, kind, value, composing]);

  useEffect(() => {
    if (visible && active >= 0) list.current?.children[active]?.scrollIntoView?.({ block: "nearest" });
  }, [visible, active]);

  const label = (item: Item) =>
    locale === "fa"
      ? (item.title_fa ?? item.name_fa ?? "")
      : item.title_en || item.name_en || item.title_fa || item.name_fa || "";
  const close = () => {
    setOpen(false);
    setActive(-1);
  };
  const choose = (item: Item) => {
    onChange({
      id: item.id,
      slug: item.slug,
      label: label(item),
      ...(kind === "companies" ? { size_band: item.size_band } : {}),
    });
    setText(label(item));
    setItems([]);
    close();
  };
  return (
    <div className="relative">
      <Input
        id={id}
        value={text}
        autoComplete="off"
        role="combobox"
        aria-expanded={visible}
        aria-autocomplete="list"
        aria-controls={visible ? listId : undefined}
        aria-activedescendant={visible && active >= 0 ? `${listId}-${active}` : undefined}
        aria-invalid={invalid}
        placeholder={placeholder}
        onChange={(event) => {
          setText(event.target.value);
          setItems([]);
          setActive(-1);
          if (value) onChange(null);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={close}
        onCompositionStart={() => setComposing(true)}
        onCompositionEnd={() => setComposing(false)}
        onKeyDown={(event) => {
          if (composing || event.nativeEvent.isComposing || value || !items.length) return;
          if (event.key === "ArrowUp" || event.key === "ArrowDown") {
            event.preventDefault();
            const down = event.key === "ArrowDown";
            setOpen(true);
            setActive((index) =>
              index < 0 ? (down ? 0 : items.length - 1) : (index + (down ? 1 : -1) + items.length) % items.length,
            );
          } else if (visible && event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            close();
          } else if (visible && event.key === "Enter") {
            event.preventDefault();
            const item = items[active];
            if (item) choose(item);
          }
        }}
      />
      {visible ? (
        <ul
          ref={list}
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-md border border-border bg-surface shadow-lg"
        >
          {items.map((item, index) => (
            <li
              key={item.id}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              className="flex min-h-11 w-full cursor-pointer items-center wrap-anywhere px-3 py-2 text-start text-sm hover:bg-bg-subtle aria-selected:bg-bg-subtle"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(item)}
            >
              {label(item)}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
