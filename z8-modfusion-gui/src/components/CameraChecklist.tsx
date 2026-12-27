import { useState } from "preact/hooks";
import type { CameraGuidanceItem, WriteMode } from "../lib/types";

interface CameraChecklistProps {
  mode: WriteMode;
  guidance: CameraGuidanceItem[];
}

export function CameraChecklist({ mode, guidance }: CameraChecklistProps) {
  const items = [
    {
      id: "step-flash",
      title:
        mode === "full"
          ? "在相机内执行固件升级"
          : "安全弹出存储卡并插回相机",
      detail:
        mode === "full"
          ? "确保电池满电，安全弹出存储卡插入相机，进入「设定菜单 → 固件版本 → 升级」。"
          : "安全弹出存储卡插回相机，新写入的模型将在对应模式自动加载。",
    },
    ...(guidance.length > 0
      ? guidance
      : [
          {
            id: "strategy-switch",
            title: "开启「策略开关」以启用替换权重模型",
            detail:
              "设定菜单 → Z8 扩展设置 → 对焦策略 → 打开「策略开关」（默认关闭）。增强类模型按各自菜单开关生效。",
          },
          {
            id: "qdata-reboot",
            title: "重启相机一次使自动模式分类生效",
            detail:
              "自动模式对象分类（QData）读取卡上配置，打开开关后需重启相机一次。",
          },
        ]),
  ];

  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const toggle = (id: string) =>
    setChecked((prev) => ({ ...prev, [id]: !prev[id] }));

  return (
    <div class="rounded-xl bg-zinc-50 dark:bg-zinc-900/50 border border-zinc-200/80 dark:border-zinc-800 p-4 space-y-2.5">
      <div class="text-[12.5px] font-semibold text-zinc-700 dark:text-zinc-200">
        机内激活步骤（可逐项勾选）
      </div>
      <div class="space-y-2">
        {items.map((item, idx) => (
          <label
            key={item.id}
            class="flex items-start gap-2.5 cursor-pointer text-[12px] leading-relaxed"
          >
            <input
              type="checkbox"
              checked={!!checked[item.id]}
              onChange={() => toggle(item.id)}
              class="accent-amber-500 w-4 h-4 rounded mt-0.5 shrink-0"
            />
            <span
              class={
                checked[item.id]
                  ? "line-through text-zinc-400 dark:text-zinc-500"
                  : "text-zinc-700 dark:text-zinc-300"
              }
            >
              <span class="font-medium text-zinc-900 dark:text-zinc-100">
                {idx + 1}. {item.title}
              </span>
              <span class="block text-[11.5px] text-zinc-500 dark:text-zinc-400 mt-0.5">
                {item.detail}
              </span>
            </span>
          </label>
        ))}
      </div>
    </div>
  );
}
