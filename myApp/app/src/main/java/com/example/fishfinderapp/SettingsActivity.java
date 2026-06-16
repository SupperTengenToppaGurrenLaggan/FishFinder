package com.example.fishfinderapp;

import android.os.Bundle;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AppCompatActivity;

public class SettingsActivity extends AppCompatActivity {
    private Switch pushSwitch;
    private TextView pushHint;
    private boolean binding;
    private boolean syncInProgress;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_settings);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.settingsRoot);
        AppNavigator.setup(this);
        pushSwitch = findViewById(R.id.settingsPushSwitch);
        pushHint = findViewById(R.id.settingsPushHint);
        pushSwitch.setOnCheckedChangeListener((buttonView, isChecked) -> onPushChanged(isChecked));
        bindState();
    }

    private void bindState() {
        binding = true;
        pushSwitch.setChecked(NotificationSettingsManager.areNotificationsEnabled(this));
        binding = false;

        LocalDatabaseHelper helper = new LocalDatabaseHelper(this);
        UserProfile profile = helper.getUser();
        String fish = profile == null || profile.getFavoriteFish() == null ? "" : profile.getFavoriteFish().trim();
        pushHint.setText(fish.isEmpty()
                ? "Рыба не указана — уведомления будут приходить по региону."
                : "Мы сообщим, когда появится свежий пост по вашему региону и выбранной рыбе.");
    }

    private void onPushChanged(boolean enabled) {
        if (binding || syncInProgress) return;

        syncInProgress = true;
        pushSwitch.setEnabled(false);

        if (enabled && !NotificationSettingsManager.hasRuntimeNotificationPermission(this)) {
            NotificationSettingsManager.requestRuntimePermission(this);
            syncInProgress = false;
            pushSwitch.setEnabled(true);
            return;
        }

        NotificationSettingsManager.saveEnabled(this, enabled);

        if (enabled) {
            NotificationSettingsManager.fetchFcmToken(this);
        } else {
            NotificationSettingsManager.syncWithBackend(this);
        }

        Toast.makeText(this, enabled ? "Push-уведомления включены" : "Push-уведомления выключены", Toast.LENGTH_SHORT).show();
        pushSwitch.postDelayed(() -> {
            syncInProgress = false;
            pushSwitch.setEnabled(true);
        }, 800);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == NotificationSettingsManager.REQUEST_POST_NOTIFICATIONS) {
            boolean granted = grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            NotificationSettingsManager.saveEnabled(this, granted);

            if (granted) {
                NotificationSettingsManager.fetchFcmToken(this);
            } else {
                NotificationSettingsManager.syncWithBackend(this);
            }

            bindState();
            Toast.makeText(this, granted ? "Push-уведомления включены" : "Разрешение на уведомления не выдано", Toast.LENGTH_SHORT).show();
            syncInProgress = false;
            pushSwitch.setEnabled(true);
        }
    }
}
