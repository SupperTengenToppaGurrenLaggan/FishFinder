package com.example.fishfinderapp;

import android.app.Activity;
import android.app.Dialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.view.Gravity;
import android.view.Window;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class AppNavigator {
    private AppNavigator() {}

    public static void setup(Activity activity) {
        ImageButton menuButton = activity.findViewById(R.id.menuButton);
        ImageButton profileButton = activity.findViewById(R.id.profileButton);

        if (menuButton != null) {
            ClickGuard.setDebouncedClickListener(menuButton, () -> showMenu(activity));
        }
        if (profileButton != null) {
            ClickGuard.setDebouncedClickListener(profileButton, () -> {
                if (!(activity instanceof ProfileActivity)) {
                    Intent intent = new Intent(activity, ProfileActivity.class);
                    intent.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_SINGLE_TOP);
                    activity.startActivity(intent);
                }
            });
        }
    }

    private static void showMenu(Activity activity) {
        Dialog dialog = new Dialog(activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout container = new LinearLayout(activity);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(dp(activity, 18), dp(activity, 14), dp(activity, 18), dp(activity, 14));
        container.setBackgroundResource(R.drawable.result_card_bg);

        addMenuItem(activity, dialog, container, "Главная", R.drawable.ic_home_minimal, () -> {
            if (!(activity instanceof MainActivity)) {
                Intent intent = new Intent(activity, MainActivity.class);
                intent.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
                activity.startActivity(intent);
            }
        });
        addMenuItem(activity, dialog, container, "Поиск", R.drawable.ic_search_minimal, () -> {
            Intent intent = new Intent(activity, QuizActivity.class);
            intent.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            activity.startActivity(intent);
        });
        addMenuItem(activity, dialog, container, "Настройки", R.drawable.ic_settings_minimal, () -> {
            Intent intent = new Intent(activity, SettingsActivity.class);
            intent.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            activity.startActivity(intent);
        });
        addMenuItem(activity, dialog, container, "Юридическая информация", R.drawable.ic_document_minimal, () -> showLegalInfo(activity));

        dialog.setContentView(container);
        Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            window.setGravity(Gravity.TOP | Gravity.START);
            window.getAttributes().x = dp(activity, 24);
            window.getAttributes().y = dp(activity, 42);
        }
        dialog.show();
    }

    private static void addMenuItem(Activity activity, Dialog dialog, LinearLayout container, String title, int iconRes, Runnable action) {
        LinearLayout item = new LinearLayout(activity);
        item.setOrientation(LinearLayout.HORIZONTAL);
        item.setGravity(Gravity.CENTER_VERTICAL);
        item.setPadding(dp(activity, 14), 0, dp(activity, 14), 0);
        item.setBackgroundResource(R.drawable.menu_card_bg);
        item.setClickable(true);
        item.setFocusable(true);

        ImageView icon = new ImageView(activity);
        icon.setImageResource(iconRes);
        icon.setContentDescription(title);
        LinearLayout.LayoutParams iconParams = new LinearLayout.LayoutParams(dp(activity, 26), dp(activity, 26));
        iconParams.setMargins(0, 0, dp(activity, 12), 0);
        item.addView(icon, iconParams);

        TextView label = new TextView(activity);
        label.setText(title);
        label.setTextColor(Color.parseColor("#F2F0FF"));
        label.setTextSize(16);
        label.setGravity(Gravity.CENTER_VERTICAL);
        item.addView(label, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1));

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(dp(activity, 270), dp(activity, 48));
        params.setMargins(0, dp(activity, 5), 0, dp(activity, 5));
        item.setLayoutParams(params);
        ClickGuard.setDebouncedClickListener(item, () -> {
            dialog.dismiss();
            action.run();
        });
        container.addView(item);
    }

    public static void showLegalInfo(Activity activity) {
        Dialog dialog = new Dialog(activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout container = new LinearLayout(activity);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(dp(activity, 22), dp(activity, 20), dp(activity, 22), dp(activity, 20));
        container.setBackgroundResource(R.drawable.result_card_bg);

        TextView title = new TextView(activity);
        title.setText("О приложении FishFinder");
        title.setTextColor(Color.parseColor("#F2F0FF"));
        title.setTextSize(22);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        container.addView(title);

        TextView message = new TextView(activity);
        message.setText("FishFinder — дипломный проект с мобильным интерфейсом подбора рыболовных Telegram-постов по региону, рыбе, дате и актуальности.\n\nДанные используются только в учебных целях. Рекомендации не являются гарантией улова и требуют самостоятельной проверки пользователем.\n\nВерсия: учебная демонстрационная сборка.");
        message.setTextColor(Color.parseColor("#CFCBFF"));
        message.setTextSize(15);
        message.setLineSpacing(dp(activity, 3), 1.0f);
        LinearLayout.LayoutParams messageParams = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        messageParams.setMargins(0, dp(activity, 14), 0, dp(activity, 18));
        message.setLayoutParams(messageParams);
        container.addView(message);

        TextView ok = new TextView(activity);
        ok.setText("Понятно");
        ok.setGravity(Gravity.CENTER);
        ok.setTextColor(Color.WHITE);
        ok.setTextSize(16);
        ok.setTypeface(null, android.graphics.Typeface.BOLD);
        ok.setBackgroundResource(R.drawable.button_primary_bg);
        ClickGuard.setDebouncedClickListener(ok, dialog::dismiss);
        container.addView(ok, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(activity, 50)));

        dialog.setContentView(container);
        Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        }
        dialog.show();
    }

    private static int dp(Activity activity, int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }
}
