package com.example.fishfinderapp;

public class UpdateProfileResponse {
    private boolean ok;
    private String user_id;
    private String error;

    public boolean isOk() { return ok; }
    public String getUser_id() { return user_id; }
    public String getError() { return error; }
}
