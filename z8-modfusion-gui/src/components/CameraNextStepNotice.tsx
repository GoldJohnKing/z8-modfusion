import { Info } from "lucide-preact";
import type { WriteMode } from "../lib/types";

interface CameraNextStepNoticeProps {
  mode: WriteMode;
}

export function CameraNextStepNotice({ mode }: CameraNextStepNoticeProps) {
  const description =
    mode === "full"
      ? "请先安全弹出存储卡，再将存储卡插入相机。确认电池电量充足后，进入「设定菜单 → 固件版本 → 升级」执行固件升级。"
      : "请先安全弹出存储卡，再将存储卡插回相机。新写入的模型会在对应模式下自动加载，无需执行固件升级。";

  return (
    <div class="rounded-xl bg-zinc-50 dark:bg-zinc-900/50 border border-zinc-200/80 dark:border-zinc-800 p-4 flex items-start gap-3">
      <Info class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
      <div class="space-y-1 text-[12px] leading-relaxed">
        <div class="text-[12.5px] font-semibold text-zinc-800 dark:text-zinc-100">
          下一步操作
        </div>
        <p class="text-zinc-600 dark:text-zinc-300">{description}</p>
      </div>
    </div>
  );
}
