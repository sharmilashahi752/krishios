"use client";
import { Alert, Modal } from "./ui";
import { dateTime } from "@/lib/format";
import { tr } from "@/lib/i18n";

export interface ResetCodeInfo {
  username: string;
  code: string;
  expires_at: string;
}

/** Shows a one-time password code. It cannot be shown again, only replaced. */
export function ResetCodeModal({ info, onClose }: { info: ResetCodeInfo | null; onClose: () => void }) {
  return (
    <Modal open={info !== null} onClose={onClose} title={tr("Password reset code")}>
      {info && (
        <div className="space-y-4 text-sm">
          <p>{tr("Give this code to {user} in person or by phone. It works once, until {time}.", { user: info.username, time: dateTime(info.expires_at) })}</p>
          <p className="num rounded-xl border border-line bg-stone-50 py-4 text-center text-2xl font-semibold tracking-widest">{info.code}</p>
          <p className="text-stone-500">{tr("They open “Forgot your password?” on the sign-in page and choose a new password.")}</p>
          <Alert tone="amber">{tr("Anyone with this code can sign in as this person. It is not shown again.")}</Alert>
        </div>
      )}
    </Modal>
  );
}
