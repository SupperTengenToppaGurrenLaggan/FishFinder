package com.example.fishfinderapp;

import android.os.Bundle;
import android.widget.Button;
import android.widget.EditText;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

public class EditProfileActivity extends AppCompatActivity {
    private LocalDatabaseHelper databaseHelper;
    private UserProfile userProfile;
    private EditText nameInput, cityInput, fishInput;
    private Button saveButton;
    private boolean isSaving;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_edit_profile);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.editProfileRoot);
        AppNavigator.setup(this);
        databaseHelper = new LocalDatabaseHelper(this);
        nameInput = findViewById(R.id.editProfileNameInput);
        cityInput = findViewById(R.id.editProfileCityInput);
        fishInput = findViewById(R.id.editProfileFishInput);
        saveButton = findViewById(R.id.saveEditProfileButton);
        ClickGuard.setDebouncedClickListener(saveButton, this::saveProfile);

        fillProfile();
    }

    private void fillProfile() {
        userProfile = databaseHelper.getUser();
        if (userProfile == null) {
            nameInput.setText("");
            cityInput.setText("");
            fishInput.setText("");
            return;
        }
        nameInput.setText(emptyIfNull(userProfile.getName()));
        cityInput.setText(emptyIfNull(userProfile.getCity()));
        fishInput.setText(emptyIfNull(userProfile.getFavoriteFish()));
    }

    private void saveProfile() {
        if (isSaving) {
            return;
        }
        if (userProfile == null) {
            Toast.makeText(this, "Профиль не найден", Toast.LENGTH_SHORT).show();
            return;
        }

        String name = nameInput.getText().toString().trim();
        String city = cityInput.getText().toString().trim();
        String fish = fishInput.getText().toString().trim();
        if (name.isEmpty() || city.isEmpty()) {
            Toast.makeText(this, "Имя и город обязательны", Toast.LENGTH_SHORT).show();
            return;
        }

        setSaving(true);
        databaseHelper.updateProfile(name, city, fish, userProfile.getAvatarUri());
        RetrofitClient.getApiService().updateProfile(new UpdateProfileRequest(userProfile.getUserId(), name, city, fish)).enqueue(new Callback<UpdateProfileResponse>() {
            @Override public void onResponse(Call<UpdateProfileResponse> call, Response<UpdateProfileResponse> response) {
                setSaving(false);
                if (!response.isSuccessful()) {
                    String message = response.code() >= 500
                            ? "Сервер временно недоступен. Профиль сохранён локально"
                            : "Профиль сохранён локально, но сервер отклонил обновление";
                    Toast.makeText(EditProfileActivity.this, message, Toast.LENGTH_LONG).show();
                    NotificationSettingsManager.syncWithBackend(EditProfileActivity.this);
                    finish();
                    return;
                }
                Toast.makeText(EditProfileActivity.this, "Профиль сохранён", Toast.LENGTH_SHORT).show();
                NotificationSettingsManager.syncWithBackend(EditProfileActivity.this);
                finish();
            }

            @Override public void onFailure(Call<UpdateProfileResponse> call, Throwable t) {
                setSaving(false);
                Toast.makeText(EditProfileActivity.this, "Нет сети. Профиль сохранён локально", Toast.LENGTH_LONG).show();
                NotificationSettingsManager.syncWithBackend(EditProfileActivity.this);
                finish();
            }
        });
    }

    private void setSaving(boolean saving) {
        isSaving = saving;
        if (saveButton != null) {
            saveButton.setEnabled(!saving);
            saveButton.setText(saving ? "Сохранение..." : "Сохранить");
        }
    }

    private String emptyIfNull(String value) {
        return value == null ? "" : value;
    }
}
