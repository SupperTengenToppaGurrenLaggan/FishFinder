package com.example.fishfinderapp;

import android.Manifest;
import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.preference.PreferenceManager;
import android.view.Window;
import android.widget.LinearLayout;
import android.widget.TextView;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

import android.util.Log;

import com.google.firebase.messaging.FirebaseMessaging;

public final class NotificationSettingsManager {
    public static final String KEY_ENABLED = "notifications_enabled";
    public static final String KEY_PROMPT_SHOWN = "notifications_prompt_shown";
    public static final String KEY_FCM_TOKEN = "fcm_token";
    public static final int REQUEST_POST_NOTIFICATIONS = 9301;

    private NotificationSettingsManager() {}

    public static boolean areNotificationsEnabled(Context context) {
        return PreferenceManager.getDefaultSharedPreferences(context).getBoolean(KEY_ENABLED, false);
    }

    public static void saveEnabled(Context context, boolean enabled) {
        PreferenceManager.getDefaultSharedPreferences(context).edit()
                .putBoolean(KEY_ENABLED, enabled)
                .putBoolean(KEY_PROMPT_SHOWN, true)
                .apply();
    }

    public static void setPromptShown(Context context) {
        PreferenceManager.getDefaultSharedPreferences(context).edit().putBoolean(KEY_PROMPT_SHOWN, true).apply();
    }

    public static boolean wasPromptShown(Context context) {
        return PreferenceManager.getDefaultSharedPreferences(context).getBoolean(KEY_PROMPT_SHOWN, false);
    }

    public static boolean hasRuntimeNotificationPermission(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true;
        return ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
    }

    public static void requestRuntimePermission(Activity activity) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            ActivityCompat.requestPermissions(activity, new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQUEST_POST_NOTIFICATIONS);
        }
    }

    public static String getPreparedFcmToken(Context context) {
        // Архитектурная заготовка для Firebase Cloud Messaging.
        // Когда Firebase будет подключён и появится google-services.json, здесь можно получать актуальный token.
        SharedPreferences prefs = PreferenceManager.getDefaultSharedPreferences(context);
        return prefs.getString(KEY_FCM_TOKEN, "");
    }

    public static void saveFcmToken(Context context, String token) {
        PreferenceManager.getDefaultSharedPreferences(context).edit()
                .putString(KEY_FCM_TOKEN, token == null ? "" : token)
                .apply();
    }

    public static void fetchFcmToken(Context context) {
        try {
            FirebaseMessaging.getInstance().getToken()
                    .addOnCompleteListener(task -> {
                        if (!task.isSuccessful()) {
                            Log.w("FCM", "Не удалось получить FCM token", task.getException());
                            return;
                        }

                        String token = task.getResult();
                        Log.d("FCM", "FCM token received, length=" + (token == null ? 0 : token.length()));

                        saveFcmToken(context, token);
                        syncWithBackend(context);
                    });
        } catch (Throwable t) {
            Log.w("FCM", "Firebase Messaging недоступен", t);
        }
    }

    public static void syncWithBackend(Context context) {
        try {
            LocalDatabaseHelper helper = new LocalDatabaseHelper(context);
            UserProfile user = helper.getUser();
            if (user == null || user.getUserId() == null || user.getUserId().trim().isEmpty()) return;

            boolean enabled = areNotificationsEnabled(context);
            String token = getPreparedFcmToken(context);
            RetrofitClient.getApiService().updatePushSettings(
                    new UpdatePushSettingsRequest(user.getUserId(), enabled, token)
            ).enqueue(new Callback<UpdatePushSettingsResponse>() {
                @Override public void onResponse(Call<UpdatePushSettingsResponse> call, Response<UpdatePushSettingsResponse> response) { }
                @Override public void onFailure(Call<UpdatePushSettingsResponse> call, Throwable t) { }
            });
        } catch (Throwable ignored) {
            // Push sync must never break the app startup or profile/settings screens.
        }
    }

    public static void showFirstLaunchDialog(Activity activity, Runnable continueAction) {
        if (wasPromptShown(activity)) {
            continueAction.run();
            return;
        }

        Dialog dialog = new Dialog(activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setCancelable(false);

        LinearLayout container = new LinearLayout(activity);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(dp(activity, 22), dp(activity, 20), dp(activity, 22), dp(activity, 20));
        container.setBackgroundResource(R.drawable.result_card_bg);

        TextView title = new TextView(activity);
        title.setText("Уведомления FishFinder");
        title.setTextColor(Color.parseColor("#F2F0FF"));
        title.setTextSize(22);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        container.addView(title);

        TextView message = new TextView(activity);
        message.setText("Хотите получать уведомления о свежих рыболовных постах по вашему региону?");
        message.setTextColor(Color.parseColor("#CFCBFF"));
        message.setTextSize(16);
        message.setLineSpacing(dp(activity, 3), 1.0f);
        LinearLayout.LayoutParams msgParams = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        msgParams.setMargins(0, dp(activity, 14), 0, dp(activity, 14));
        container.addView(message, msgParams);

        TextView legal = new TextView(activity);
        legal.setText("Push-уведомления используются только для информирования пользователя о новых рыболовных постах по выбранным параметрам. Проект является дипломной демонстрационной работой.");
        legal.setTextColor(Color.parseColor("#A8A2E8"));
        legal.setTextSize(12);
        legal.setLineSpacing(dp(activity, 2), 1.0f);
        container.addView(legal);

        TextView enable = dialogButton(activity, "Включить уведомления", true);
        TextView later = dialogButton(activity, "Не сейчас", false);
        LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(activity, 50));
        buttonParams.setMargins(0, dp(activity, 16), 0, 0);
        container.addView(enable, buttonParams);
        LinearLayout.LayoutParams laterParams = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(activity, 50));
        laterParams.setMargins(0, dp(activity, 8), 0, 0);
        container.addView(later, laterParams);

        enable.setOnClickListener(v -> {
            dialog.dismiss();
            setPromptShown(activity);
            if (hasRuntimeNotificationPermission(activity)) {
                saveEnabled(activity, true);
                fetchFcmToken(activity);
                continueAction.run();
            } else {
                requestRuntimePermission(activity);
            }
        });
        later.setOnClickListener(v -> {
            dialog.dismiss();
            saveEnabled(activity, false);
            syncWithBackend(activity);
            continueAction.run();
        });

        try {
            dialog.setContentView(container);
            Window window = dialog.getWindow();
            if (window != null) window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            if (!activity.isFinishing()) {
                dialog.show();
            } else {
                saveEnabled(activity, false);
                continueAction.run();
            }
        } catch (Throwable t) {
            saveEnabled(activity, false);
            continueAction.run();
        }
    }

    private static TextView dialogButton(Activity activity, String text, boolean primary) {
        TextView button = new TextView(activity);
        button.setText(text);
        button.setGravity(android.view.Gravity.CENTER);
        button.setTextSize(16);
        button.setTypeface(null, android.graphics.Typeface.BOLD);
        button.setTextColor(Color.WHITE);
        button.setBackgroundResource(primary ? R.drawable.button_primary_bg : R.drawable.menu_card_bg);
        return button;
    }

    private static int dp(Activity activity, int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }
}
