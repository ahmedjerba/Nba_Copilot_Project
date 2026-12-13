-- Migration 002 : Ajout de last_evaluation JSONB à la table scenarios
ALTER TABLE scenarios
ADD COLUMN IF NOT EXISTS last_evaluation JSONB;
