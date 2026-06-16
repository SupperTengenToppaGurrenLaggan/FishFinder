package com.example.fishfinderapp;

public class UpdatePushSettingsResponse {
    private boolean ok;
    private String user_id;
    private String error;

    public boolean isOk() { return ok; }
    public String getUserId() { return user_id; }
    public String getError() { return error; }
}
