import { LogOut } from "lucide-react";

export function PlayerSignOut({ fa }: { fa: boolean }) {
  return (
    <details className="w-full border-t border-line pt-4 text-start">
      <summary className="cursor-pointer text-sm font-medium">
        <LogOut aria-hidden className="mx-1 inline size-4" />
        {fa ? "خروج از آزمون‌گیر توان روی این دستگاه" : "Sign out of the Tavan player on this device"}
      </summary>
      <p className="mt-2 text-sm leading-6 text-muted">
        {fa
          ? "اگر با حساب رسانا وارد شده‌اید، از آن هم خارج می‌شوید. دسترسی به همهٔ آزمون‌ها در این مرورگر بسته می‌شود و پاسخ‌های ارسال‌نشده ممکن است پاک شوند. پیش از خروج ارسال پاسخ‌ها را بررسی کنید."
          : "If you signed in with Resana, this signs you out there too. This closes all attempts in this browser and can erase unsent answers. Check that all answers have synced before signing out."}
      </p>
      <form action="/api/auth/logout" method="post">
        <button
          type="submit"
          className="mt-2 min-h-11 rounded-control border border-line px-4 text-sm font-medium hover:bg-surface-2"
        >
          {fa ? "تأیید خروج" : "Confirm sign out"}
        </button>
      </form>
    </details>
  );
}
