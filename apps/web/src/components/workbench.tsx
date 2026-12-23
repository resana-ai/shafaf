"use client";
import { ArrowLeftRight, ChartNoAxesCombined, RotateCcw } from "lucide-react";
import { useState } from "react";
import { parseAmount } from "@/lib/amount";

const empty = () => ({ salary: "", bonus: "", cost: "" });
type Offer = ReturnType<typeof empty>;
export function annual(value: Offer) {
  const pay = parseAmount(value.salary);
  const bonus = /^\s*[0۰٠]?\s*$/.test(value.bonus) ? 0 : parseAmount(value.bonus);
  const cost = /^\s*[0۰٠]?\s*$/.test(value.cost) ? 0 : parseAmount(value.cost);
  if (!pay || bonus === null || cost === null) return null;
  const amount = (pay - cost) * 12 + bonus;
  return Number.isSafeInteger(amount) ? amount : null;
}
export function OfferComparison({ fa }: { fa: boolean }) {
  const [left, setLeft] = useState(empty);
  const [right, setRight] = useState(empty);
  const a = annual(left),
    b = annual(right);
  const money = (number: number) =>
    number.toLocaleString(fa ? "fa-IR" : "en", { maximumFractionDigits: 0 }) + (fa ? " تومان" : " toman");
  const fields = [
    ["salary", fa ? "دریافتی ماهانه" : "Monthly take-home"],
    ["bonus", fa ? "پاداش قطعی سالانه" : "Guaranteed annual bonus"],
    ["cost", fa ? "هزینهٔ ماهانهٔ رفت‌وآمد" : "Monthly commute"],
  ] as const;
  const form = (offer: Offer, update: (o: Offer) => void, label: string) => (
    <fieldset className="grid gap-3">
      <legend className="mb-3 font-bold">{label}</legend>
      {fields.map(([key, text]) => (
        <label key={key}>
          {text}
          <input
            dir="ltr"
            type="text"
            inputMode="decimal"
            value={offer[key]}
            placeholder={key === "salary" ? (fa ? "۴۲ میلیون" : "42m") : "0"}
            onChange={(e) => update({ ...offer, [key]: e.target.value })}
          />
        </label>
      ))}
      {offer.salary && annual(offer) === null ? (
        <p role="alert">{fa ? "مبلغ‌ها را بررسی کنید." : "Check the amounts."}</p>
      ) : null}
    </fieldset>
  );
  return (
    <section className="workbench">
      <header>
        <ChartNoAxesCombined aria-hidden />
        <div>
          <h2>{fa ? "مقایسهٔ دو پیشنهاد کاری" : "Compare two offers"}</h2>
          <p>
            {fa
              ? "تومان وارد کنید. با دریافتی خالص خودتان مقایسه کنید. مبلغ‌ها فقط در این صفحه می‌مانند."
              : "Enter take-home amounts in toman. These values stay in this tab. No tax estimates are applied."}
          </p>
        </div>
      </header>
      <div className="grid gap-5 sm:grid-cols-2">
        {form(left, setLeft, fa ? "پیشنهاد اول" : "Offer A")}
        {form(right, setRight, fa ? "پیشنهاد دوم" : "Offer B")}
      </div>
      {a !== null && b !== null ? (
        <div className="wb-stats" aria-live="polite">
          <span>
            {fa ? "سالانهٔ پیشنهاد اول" : "A per year"}
            <b>{money(a)}</b>
          </span>
          <span>
            {fa ? "سالانهٔ پیشنهاد دوم" : "B per year"}
            <b>{money(b)}</b>
          </span>
          <span>
            {fa ? "اختلاف ماهانهٔ دوم با اول" : "Monthly difference B − A"}
            <b dir="auto">
              {b > a ? "+" : ""}
              {money((b - a) / 12)}
            </b>
          </span>
        </div>
      ) : null}
      <div className="wb-row">
        <button
          type="button"
          onClick={() => {
            setLeft(right);
            setRight(left);
          }}
        >
          <ArrowLeftRight aria-hidden />
          {fa ? "جابه‌جایی" : "Swap"}
        </button>
        <button
          type="button"
          onClick={() => {
            setLeft(empty());
            setRight(empty());
          }}
        >
          <RotateCcw aria-hidden />
          {fa ? "پاک کردن" : "Reset"}
        </button>
      </div>
    </section>
  );
}
