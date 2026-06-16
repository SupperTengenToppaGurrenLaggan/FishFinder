package com.example.fishfinderapp;

import android.os.SystemClock;
import android.view.View;

import java.util.WeakHashMap;

public final class ClickGuard {
    private static final long DEFAULT_INTERVAL_MS = 600L;
    private static final WeakHashMap<View, Long> LAST_CLICK_BY_VIEW = new WeakHashMap<>();

    private ClickGuard() {}

    public static void setDebouncedClickListener(View view, Runnable action) {
        setDebouncedClickListener(view, DEFAULT_INTERVAL_MS, action);
    }

    public static void setDebouncedClickListener(View view, long minIntervalMs, Runnable action) {
        if (view == null || action == null) {
            return;
        }
        view.setOnClickListener(v -> {
            long now = SystemClock.elapsedRealtime();
            Long last = LAST_CLICK_BY_VIEW.get(v);
            if (last != null && now - last < minIntervalMs) {
                return;
            }
            LAST_CLICK_BY_VIEW.put(v, now);
            action.run();
        });
    }
}
