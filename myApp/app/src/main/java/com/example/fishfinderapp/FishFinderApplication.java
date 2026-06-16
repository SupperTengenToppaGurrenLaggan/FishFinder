package com.example.fishfinderapp;

import android.app.Application;
import android.preference.PreferenceManager;
import org.osmdroid.config.Configuration;

import java.io.File;


public class FishFinderApplication extends Application {

    public static final String MAP_USER_AGENT = "FishFinderDiplomApp/1.0";

    @Override
    public void onCreate() {
        super.onCreate();

        Configuration.getInstance().load(
                this,
                PreferenceManager.getDefaultSharedPreferences(this)
        );

        Configuration.getInstance().setUserAgentValue(MAP_USER_AGENT);
        Configuration.getInstance().setOsmdroidBasePath(new File(getCacheDir(), "osmdroid"));
        Configuration.getInstance().setOsmdroidTileCache(new File(getCacheDir(), "osmdroid/tiles"));
    }
}
