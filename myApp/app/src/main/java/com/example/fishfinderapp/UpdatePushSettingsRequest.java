package com.example.fishfinderapp;

public class UpdatePushSettingsRequest {
    private final String user_id;
    private final boolean notifications_enabled;
    private final String fcm_token;

    public UpdatePushSettingsRequest(String userId, boolean notificationsEnabled, String fcmToken) {
        this.user_id = userId;
        this.notifications_enabled = notificationsEnabled;
        this.fcm_token = fcmToken;
    }
}
