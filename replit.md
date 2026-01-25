# Coffee Bot

## Overview
A Telegram bot for a family coffee delivery service. Built with Python and aiogram 3.x.

## Project Structure
- `coffee_bot.py` - Main bot file with all handlers and logic
- `requirements.txt` - Python dependencies

## Running the Bot

### Environment Variables Required
- `TOKEN` - Telegram Bot API token (required, get from @BotFather on Telegram)

### Admin Configuration
Admin IDs are hardcoded in `coffee_bot.py` (ADMIN_IDS variable). Update these IDs to match your Telegram user IDs.

## Features
- Coffee menu display
- Order placement with sugar level selection
- Cart management (add multiple items)
- Admin notifications for new orders
- Order accept/cancel functionality for admins
- Keep-alive web server for UptimeRobot monitoring (port 5000)

## Technology Stack
- Python 3.11
- aiogram 3.x (async Telegram bot framework)
- FSM (Finite State Machine) for order flow

## Recent Changes
- Migrated from Railway to Replit environment
- Fixed requirements.txt to use aiogram instead of pyTelegramBotAPI
- Removed hardcoded token for security
