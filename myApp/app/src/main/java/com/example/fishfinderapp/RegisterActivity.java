package com.example.fishfinderapp;

import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.preference.PreferenceManager;
import android.text.Editable;
import android.text.TextWatcher;
import android.widget.ArrayAdapter;
import android.widget.AutoCompleteTextView;
import android.widget.Button;
import android.widget.EditText;
import android.widget.Toast;

import androidx.annotation.NonNull;

import androidx.appcompat.app.AppCompatActivity;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

public class RegisterActivity extends AppCompatActivity {
    private EditText nameInput, phoneInput, fishInput;
    private AutoCompleteTextView cityInput;
    private LocalDatabaseHelper databaseHelper;
    private Button sendButton;
    private boolean isSubmitting;

    private final List<String> fallbackCities = Arrays.asList(
            "Москва", "Санкт-Петербург", "Казань", "Новосибирск", "Екатеринбург",
            "Нижний Новгород", "Самара", "Ростов-на-Дону", "Владивосток", "Хабаровск",
            "Приморский край", "Хабаровский край", "Камчатский край", "Сахалинская область"
    );
    private List<String> allowedCities = new ArrayList<>(fallbackCities);

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        databaseHelper = new LocalDatabaseHelper(this);
        setContentView(R.layout.activity_register);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.registerRoot);

        AppNavigator.setup(this);
        nameInput = findViewById(R.id.nameInput);
        cityInput = findViewById(R.id.cityInput);
        phoneInput = findViewById(R.id.phoneInput);
        fishInput = findViewById(R.id.fishInput);
        sendButton = findViewById(R.id.sendButton);

        setupPhoneMask();
        setupCities();
        prefillUserData();

        ClickGuard.setDebouncedClickListener(sendButton, this::submitRegistration);
    }

    private void submitRegistration() {
        if (isSubmitting) {
            return;
        }
        String name = nameInput.getText().toString().trim();
        String city = cityInput.getText().toString().trim();
        String phone = phoneInput.getText().toString().trim();
        String fish = fishInput.getText().toString().trim();

        if (name.isEmpty() || city.isEmpty() || phone.isEmpty()) {
            Toast.makeText(this, "ФИО, город и номер обязательны", Toast.LENGTH_SHORT).show();
            return;
        }
        if (!phone.matches("\\+7\\(\\d{3}\\)-\\(\\d{3}\\)-\\d{2}-\\d{2}")) {
            Toast.makeText(this, "Неверный формат телефона: +7(000)-(000)-00-00", Toast.LENGTH_LONG).show();
            return;
        }

        PreferenceManager.getDefaultSharedPreferences(this).edit().putString("user_city", city).apply();
        registerUser(name, phone, city, fish);
    }

    private void setSubmitting(boolean submitting) {
        isSubmitting = submitting;
        if (sendButton != null) {
            sendButton.setEnabled(!submitting);
            sendButton.setText(submitting ? "Отправка..." : "Продолжить");
        }
    }

    private void prefillUserData() {
        UserProfile profile = databaseHelper.getUser();
        if (profile == null) return;
        nameInput.setText(profile.getName());
        cityInput.setText(profile.getCity());
        phoneInput.setText(profile.getPhone());
        fishInput.setText(profile.getFavoriteFish());
        phoneInput.setSelection(phoneInput.getText().length());
    }

    private void setupCities() {
        SharedPreferences prefs = PreferenceManager.getDefaultSharedPreferences(this);
        String defaultCity = prefs.getString("user_city", "");
        if (defaultCity != null && !defaultCity.isEmpty()) cityInput.setText(defaultCity);
        applyCitiesAdapter(allowedCities);

        RetrofitClient.getApiService().getCities().enqueue(new Callback<CitiesResponse>() {
            @Override public void onResponse(Call<CitiesResponse> call, Response<CitiesResponse> response) {
                if (response.isSuccessful() && response.body() != null && response.body().getCities() != null) {
                    allowedCities = response.body().getCities();
                    applyCitiesAdapter(allowedCities);
                }
            }
            @Override public void onFailure(Call<CitiesResponse> call, Throwable t) {}
        });
    }

    private void applyCitiesAdapter(List<String> cities) {
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_dropdown_item_1line, cities);
        cityInput.setAdapter(adapter);
        cityInput.setThreshold(1);
    }

    private void setupPhoneMask() {
        phoneInput.addTextChangedListener(new TextWatcher() {
            boolean isEditing;
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                if (isEditing) return;
                isEditing = true;
                String digits = s.toString().replaceAll("\\D", "");
                if (digits.startsWith("8")) digits = "7" + digits.substring(1);
                if (!digits.startsWith("7")) digits = "7" + digits;
                if (digits.length() > 11) digits = digits.substring(0, 11);
                s.replace(0, s.length(), formatRuPhone(digits));
                isEditing = false;
            }
        });
        if (phoneInput.getText().toString().trim().isEmpty()) {
            phoneInput.setText("+7(");
            phoneInput.setSelection(phoneInput.getText().length());
        }
    }

    private String formatRuPhone(String digits) {
        StringBuilder sb = new StringBuilder("+7(");
        String rest = digits.length() > 1 ? digits.substring(1) : "";
        for (int i = 0; i < Math.min(3, rest.length()); i++) sb.append(rest.charAt(i));
        if (rest.length() >= 3) sb.append(")-(");
        for (int i = 3; i < Math.min(6, rest.length()); i++) sb.append(rest.charAt(i));
        if (rest.length() >= 6) sb.append(")-");
        for (int i = 6; i < Math.min(8, rest.length()); i++) sb.append(rest.charAt(i));
        if (rest.length() >= 8) sb.append("-");
        for (int i = 8; i < Math.min(10, rest.length()); i++) sb.append(rest.charAt(i));
        return sb.toString();
    }

    private void registerUser(String name, String phone, String city, String fish) {
        setSubmitting(true);
        RetrofitClient.getApiService().registerUser(new RegisterRequest(name, phone, city, fish)).enqueue(new Callback<RegisterResponse>() {
            @Override public void onResponse(Call<RegisterResponse> call, Response<RegisterResponse> response) {
                setSubmitting(false);
                if (response.isSuccessful() && response.body() != null && response.body().isOk()) {
                    databaseHelper.saveUser(response.body().getUser_id(), name, phone, city, fish);
                    Toast.makeText(RegisterActivity.this, "Регистрация завершена", Toast.LENGTH_LONG).show();
                    showNotificationChoiceThenOpenMain();
                } else {
                    databaseHelper.saveUser(databaseHelper.getOrCreateDeviceUuid(), name, phone, city, fish);
                    String message = response.code() >= 500
                            ? "Бэкенд временно недоступен, данные сохранены локально"
                            : "Не удалось завершить регистрацию на сервере, данные сохранены локально";
                    Toast.makeText(RegisterActivity.this, message, Toast.LENGTH_LONG).show();
                    showNotificationChoiceThenOpenMain();
                }
            }
            @Override public void onFailure(Call<RegisterResponse> call, Throwable t) {
                setSubmitting(false);
                databaseHelper.saveUser(databaseHelper.getOrCreateDeviceUuid(), name, phone, city, fish);
                Toast.makeText(RegisterActivity.this, "Нет сети, данные сохранены локально", Toast.LENGTH_LONG).show();
                showNotificationChoiceThenOpenMain();
            }
        });
    }

    private void showNotificationChoiceThenOpenMain() {
        NotificationSettingsManager.showFirstLaunchDialog(this, () -> {
            startActivity(new Intent(RegisterActivity.this, MainActivity.class));
            finish();
        });
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == NotificationSettingsManager.REQUEST_POST_NOTIFICATIONS) {
            boolean granted = grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            NotificationSettingsManager.saveEnabled(this, granted);
            NotificationSettingsManager.syncWithBackend(this);
            startActivity(new Intent(RegisterActivity.this, MainActivity.class));
            finish();
        }
    }
}

