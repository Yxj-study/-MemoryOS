import { AlertTriangle } from "lucide-react";
import { Button, Card } from "@/components/ui/primitives";

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "确认执行",
  danger = true,
  loading = false,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  danger?: boolean;
  loading?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <Card className="w-full max-w-md p-6 shadow-soft">
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-xl bg-danger-soft text-danger flex items-center justify-center shrink-0">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div className="flex-1">
            <h3 className="text-base font-semibold text-ink">{title}</h3>
            <p className="text-xs text-ink-muted leading-relaxed mt-1.5">{description}</p>
          </div>
        </div>
        <div className="flex justify-end gap-2.5 mt-6">
          <Button variant="secondary" onClick={onCancel} disabled={loading}>
            取消
          </Button>
          <Button variant={danger ? "danger" : "primary"} onClick={onConfirm} disabled={loading}>
            {loading ? "处理中..." : confirmLabel}
          </Button>
        </div>
      </Card>
    </div>
  );
}
